# Intersezioni tra insiemi (vista UpSet)

Il grafico **Intersezioni tra insiemi** visualizza le combinazioni **esatte** di appartenenza tra **3 e 12 insiemi binari** selezionati e ordinati dall’utente. Ogni barra mostra la cardinalità esatta di una combinazione, la matrice sottostante indica quali insiemi formano ciascuna barra con segni distinguibili anche senza colore e le barre orizzontali laterali riportano le dimensioni marginali di ogni insieme.

## Apertura e posizionamento nei menu

* **Analizza → Grafici** (`Ctrl+G`) → *Grafici* → **Intersezioni tra insiemi** (dopo *Grafico alluviale*)
* **Inserisci → Intersezioni tra insiemi…**
* **Ricerca comandi** (`Ctrl+K`), digitando *Intersezioni tra insiemi*

Un progetto sintetico riapribile è disponibile in [`Intersezioni-tra-insiemi.alab`](examples/Intersezioni-tra-insiemi.alab).

## Controlli dati e tastiera

* **Insiemi (3–12 colonne binarie)**: seleziona e ordina da 3 a 12 colonne distinte. Usa **Sposta su** / **Sposta giù** / **Inverti** oppure `Alt+Su` / `Alt+Giù` da tastiera; `Tab` sposta il focus tra i controlli, `Invio` conferma il dialogo e `F1` apre l’aiuto. Il primo insieme in elenco occupa il **bit meno significativo** (bit 0) di `Maschera`.
* **Etichetta di riga (facoltativa)**: colonna opzionale usata per identificare le righe nei dettagli, negli errori di validazione e in **Righe scartate**.
* **Tipi ammessi e precedenza degli scarti**: sono accettati solo valori binari `0`/`1` numerici e booleani reali (inclusi tipi nullable). Valori testuali (anche `Vero`/`Falso`) o numerici diversi da `0`/`1` vengono rifiutati indicando riga e colonna. Le righe seguono l’ordine rigoroso: una cella selezionata esplicitamente **esclusa** scarta l’intera riga (`Cella esclusa`); in assenza di esclusioni, un valore presente non binario produce un errore sul campo; una cella mancante scarta l’intera riga (`Valore mancante`) senza trasformarla in zero. Il filtro di vista agisce solo sulla navigazione alle righe senza alterare i conteggi.

## Visualizzazione, tabelle e ritorno alle righe originali

* **Combinazioni nel grafico (10, 20 o 40)** e **Mostra combinazione senza appartenenze (000…)**: limitano o filtrano la sola figura (indicando chiaramente quante combinazioni restano nella tabella), mentre la scheda **Intersezioni** conserva tutte le maschere osservate e il denominatore delle quote resta sempre il totale delle righe complete incluse. Il cambio di visualizzazione riusa i conteggi già calcolati.
* **Schede dei risultati**: **Intersezioni** (tutte le maschere ordinate per conteggio decrescente poi maschera numerica crescente), **Insiemi** (totali marginali), **Righe scartate** (identità e motivo) e **Impostazioni**.
* **Selezione e ritorno al foglio**: fai clic su una barra/colonna, usa le frecce `Sinistra`/`Destra` sul grafico o il selettore **Intersezione** (`Esc` annulla), oppure seleziona una riga in **Intersezioni**. Fai clic su **Mostra righe nel foglio** per selezionare esattamente le righe sorgenti visibili (mantenendo gli stessi ID anche dopo riordino del foglio). La selezione si azzera se la combinazione scompare e si mantiene al riordino delle colonne tramite l’identità degli insiemi. Le evidenziazioni transitorie sono escluse dal progetto `.alab`, dai layout e dagli export PNG/SVG/PDF.
