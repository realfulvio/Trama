# Iniziare con Trama

[Presentazione](../README.md) · [Funzionalità](features.md)

## Aprire la versione Windows

1. Apri la pagina [Download](https://github.com/realfulvio/Trama/releases).
2. Scarica `Trama-<versione>-Windows-x64.zip` (nelle release precedenti `TramaStat-<versione>-Windows-x64.zip`), non l'archivio del codice sorgente.
3. Estrai **tutta** la cartella in una posizione in cui puoi leggere e scrivere.
4. Avvia **Trama.exe** nella cartella estratta per aprire Classica Qt. Tieni l’eseguibile accanto alla cartella `_internal`.

Non serve installare Python. Sono supportati Windows 10 e 11 a 64 bit. Per vedere correttamente dialoghi e pulsanti è richiesto uno spazio schermo di almeno 1024 × 768 pixel.

La lingua si sceglie da **Edit → Language…** / **Modifica → Lingua…**. La scelta si applica al successivo avvio. I progetti conservano valori canonici, così il cambio di lingua non modifica le ricette.

## Un primo esperimento

Crea una tabella XY per coordinate e serie, Column per gruppi indipendenti o Grouped per esperimenti con gruppi e repliche. Seleziona una cella e incolla l'intervallo da Excel. Puoi anche importare CSV, TSV e XLSX.

Scegli un metodo da **Analyze / Analizza**, imposta le colonne e consulta i fogli dei risultati. Le analisi collegate si aggiornano dopo le modifiche dei dati. Il catalogo e i campi principali sono tradotti; parte delle tabelle dei risultati e alcuni editor specialistici restano in inglese. Una cella esclusa resta nel foglio e viene omessa dal calcolo; non viene cancellata.

Nel foglio seleziona **Anteprima del grafico** e **Formato** per lavorare sui dati, sul grafico collegato e sull’Ispettore. Nel foglio grafico usa **Format Graph / Formatta grafico** o l'Inspector per personalizzarlo. Un layout raccoglie più grafici nello stesso foglio. I risultati possono diventare nuovi dati tramite **Use Result as Data**.

Salva il progetto in formato `.alab`: mantiene tabelle, formule, esclusioni, impostazioni delle analisi, stili, layout e fogli Info. Esporta le tabelle in CSV e le figure in SVG, PDF, PNG o TIFF; per una raccolta di figure è disponibile il PDF multipagina.

## Riutilizzare campi e costanti nei fogli Info

In **Impostazioni → Impostazioni dei fogli Info…** fai doppio clic sulle celle per preparare i nomi e i valori iniziali. Puoi lasciare vuoto il valore, spostare i campi e aggiungere la data di creazione in prima riga. Le preferenze valgono per i nuovi fogli Info. Quelli già salvati mantengono i propri dati.

Per avere un foglio Info per ogni nuova tabella, attiva **Crea un foglio Info collegato per ogni nuova tabella dati**. L’opzione è inizialmente disattivata. Se la costante `Scale` vale `2,5`, la formula `=X * INFO("Scale")` restituisce `0,25` per X uguale a `0,1`.

Per copiare campi e note, apri il foglio Info di origine e scegli **Inserisci → Nuovo foglio Info…**. In **Parti da** seleziona la copia e scegli la tabella di destinazione. Le costanti della copia sono inizialmente disattivate. Prima di abilitarle controlla che nella stessa tabella i nomi siano univoci.

## Lasciare una nota su un foglio

Seleziona il foglio e scegli **Inserisci → Nuova nota flottante**. Scegli un colore e scrivi la nota. Per cambiare lo sfondo, usa il quadratino colorato in alto oppure fai clic destro sul testo e scegli **Colore della nota**. Il colore del testo si regola separatamente.

Con **Riduci nota** resta visibile solo la barra del titolo. **Espandi nota** riapre il testo. Se il foglio contiene più note, scegli quella da leggere dall’elenco in alto. Le note rimangono legate al foglio anche dopo aver salvato e riaperto il progetto.

## Ritrovare un foglio nel Navigatore

Per cambiare l’ordine nella sezione attiva, scegli **Modifica → Riordina fogli…** oppure fai clic destro sul nome di un foglio. Trascina un nome o usa **Alt+↑** e **Alt+↓**. L’anteprima aiuta a distinguere grafici con titoli simili. **Ripristina ordine iniziale** torna alla sequenza che vedevi all’apertura del dialogo. **OK** applica l’ordine anche alla Galleria. Le righe dei dati e i collegamenti restano invariati.

Con **Famiglia → Evidenzia tutti i fogli** assegni lo stesso colore ai fogli della famiglia attiva, compresi quelli nascosti dalla ricerca. Se un layout contiene anche un grafico estraneo alla famiglia, quel grafico mantiene il proprio colore.

Con **Famiglia → Stampa famiglia…** controlli in un’unica anteprima i fogli collegati, nell’ordine del Navigatore. La stampa comprende tutte le schede dei risultati. Le pagine sono numerate di seguito, così puoi scegliere un intervallo anche tra fogli diversi.

Per esportare solo le figure della famiglia, scegli **Famiglia → Esporta tutti i grafici…** oppure **Esporta tutti i layout…**. Controlla l’elenco prima di confermare. Un layout condiviso conserva anche i pannelli di altre famiglie. Se vuoi escluderli, esporta i singoli grafici della famiglia.

Per distinguere un foglio dagli altri, aprilo e scegli **Modifica → Evidenzia foglio**. Puoi anche fare clic destro sul nome di un altro foglio nel Navigatore per assegnargli un colore senza cambiare pagina. Una spunta indica il colore attuale. La striscia al margine resta visibile quando selezioni il foglio. Per toglierla scegli **Rimuovi evidenziazione**.

Il progetto conserva il colore. La 0.150 legge ambra, verde, blu e viola. Se apri il progetto con quella versione, i fogli in giallo, rosso, arancione o grigio appaiono senza evidenziazione. Salvando di nuovo con la 0.150 perdi quei quattro colori.

## File di esempio

[Scarica il progetto dimostrativo delle schermate](examples/Laboratorio.alab). Contiene solo dati sintetici: repliche XY, un fit globale di due serie con plateau condiviso sulle medie delle repliche, un confronto grafico di trattamenti e un layout. Le stime sono dimostrative, non osservazioni sperimentali.

## Scorciatoie utili

| Azione | Scorciatoia |
| --- | --- |
| Copia / incolla | Ctrl+C / Ctrl+V |
| Incolla speciale | Ctrl+Shift+V |
| Incolla trasposto | Ctrl+Shift+T |
| Annulla / ripeti nella griglia | Ctrl+Z / Ctrl+Y |

Per migrare un progetto di un altro programma consulta la [compatibilità](compatibility.md). Per licenza, validazione e componenti inclusi consulta le [note legali](legal.md).


### Ordine delle categorie

Per scegliere l’ordine delle categorie di una colonna, seleziona una sua cella e apri **Cambia → Ordine categorie…**. Usa **Sposta su** e **Sposta giù**. L’ordine si applica ai grafici a distribuzioni raggruppate e alle legende dei grafici a dispersione. Le categorie aggiunte in seguito vengono mostrate in coda. **Ordine automatico** torna all’ordine di prima apparizione nei dati. La preferenza resta nel progetto `.alab` e la puoi annullare con **Modifica → Annulla**.
