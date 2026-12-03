# Iniziare con Trama

[Presentazione](../README.md) · [Funzionalità](features.md) · [Indice delle guide](indice.md) · [English](getting-started.en.md)

## Installare la versione Windows

1. Apri la pagina dei [download](https://github.com/realfulvio/Trama/releases/latest).
2. Scarica **`Trama-<versione>-Windows-x64-Setup.exe`** per installarla, oppure **`Trama-<versione>-Windows-x64.zip`** se preferisci una cartella da usare senza installazione. Non serve l'archivio del codice sorgente.
3. Con lo ZIP, estrai **tutta** la cartella in una posizione dove puoi scrivere e avvia **Trama.exe**, lasciandolo accanto alla cartella `_internal`.

Funziona su Windows 10 e 11 a 64 bit, senza installare Python. Serve uno schermo di almeno 1024 × 768 pixel.

La lingua si cambia da **Impostazioni → Lingua…** e vale dal riavvio successivo. Cambiare lingua non modifica i progetti: le impostazioni delle analisi sono salvate allo stesso modo in italiano e in inglese.

## Un primo esperimento

1. **Inserisci → Nuova tabella** (Ctrl+T) e scegli il tipo:
   * **XY**: una X e una o più serie di Y, per curve e regressioni;
   * **Colonne**: un gruppo per colonna, per confrontare gruppi indipendenti;
   * **Raggruppata**: righe e colonne di gruppi con le repliche, per esperimenti a due fattori.
2. Seleziona una cella e incolla i dati da Excel con Ctrl+V. In alternativa usa **File → Importa nel progetto…** per CSV, TSV e XLSX.
3. **Analisi → Analizza…** (Ctrl+Shift+A): scegli il metodo, indica le colonne e premi **Esegui analisi**. I risultati compaiono in fogli nuovi, nella sezione **Risultati** del Navigatore.
4. **Inserisci → Nuovo grafico…** (Ctrl+G) crea il grafico dei dati. **Cambia → Formato grafico** (Ctrl+Shift+F) e l'**Ispettore** (Ctrl+Shift+I) ne cambiano l'aspetto.
5. **Inserisci → Nuovo layout…** (Ctrl+L) mette più grafici sulla stessa pagina.

Se modifichi i dati, le analisi e i grafici collegati si aggiornano. Per non usare un valore senza cancellarlo, selezionalo e premi Ctrl+E (**Escludi / includi cella**): resta nel foglio ma esce dai calcoli. Un risultato può diventare un nuovo foglio di dati con **Analisi → Usa risultato come dati**.

I nomi dei fogli dei risultati e le intestazioni delle loro colonne restano in inglese anche con l'interfaccia in italiano.

## Salvare ed esportare

Il progetto si salva in formato `.alab` (Ctrl+S): contiene tabelle, formule, esclusioni, impostazioni delle analisi, grafici, layout e note. Con **File → Esporta…** salvi una tabella in CSV o una figura in SVG, PDF, PNG o TIFF; **File → Esporta più fogli in PDF…** mette più figure in un solo PDF.

## Progetto di esempio

[Laboratorio.alab](examples/Laboratorio.alab) contiene solo dati inventati: repliche XY, un fit globale di due serie con un plateau in comune, un confronto fra trattamenti e un layout. Serve a provare il programma; le stime non vengono da esperimenti veri. Altri progetti di esempio, uno per analisi, sono nella cartella [examples](examples/) e sono citati nelle guide.

## Ordine delle categorie

Per decidere in che ordine compaiono le categorie di una colonna, seleziona una sua cella e apri **Cambia → Ordine categorie…**. Sposta le voci con **Sposta su** e **Sposta giù**. L'ordine vale per i grafici a distribuzioni raggruppate e per le legende dei grafici a dispersione; le categorie aggiunte dopo vanno in fondo. **Ordine automatico** torna all'ordine in cui compaiono nei dati. La scelta resta nel progetto e si può annullare con Ctrl+Z.

## Scorciatoie utili

| Azione | Scorciatoia |
| --- | --- |
| Copia / incolla | Ctrl+C / Ctrl+V |
| Incolla speciale | Ctrl+Shift+V |
| Incolla trasposto | Ctrl+Shift+T |
| Annulla / ripeti | Ctrl+Z / Ctrl+Y |
| Escludi o includi la cella | Ctrl+E |
| Ricalcola | F9 |
| Elenco completo delle scorciatoie | F1 |

## Dove andare dopo

* [Indice delle guide](indice.md), per argomento.
* [Formati e compatibilità](compatibility.md), per portare progetti da altri programmi.
* [Licenza e limiti di validazione](legal.md).
