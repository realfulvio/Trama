# Anteprima in Esporta più figure

**File → Esporta più figure…** mostra un'anteprima del grafico o del layout della riga corrente, accanto
all'elenco e alle opzioni del lotto. Non è un nuovo editor: nomi, cartella, Tutti/Nessuno, formato, larghezza,
DPI, testo SVG, sfondo trasparente, conflitti e resoconto finale restano quelli esistenti.

## Uso

- La **riga corrente** (mouse o frecce) guida l'anteprima; le **spunte** guidano solo il lotto. Cambiare riga
  non spunta né toglie la spunta; `Spazio` agisce solo sulla spunta della riga corrente. Si può guardare
  anche una riga pronta non selezionata e l'anteprima funziona senza aver ancora scelto la cartella.
- Il pannello mostra il nome della figura, il titolo disegnato, tipo (Grafico/Layout), formato, misure finali
  in mm e, solo per PNG, i pixel finali. Per SVG e PDF le misure sono solo in mm e una nota ricorda che
  l'anteprima è raster mentre l'esportazione resta vettoriale.
- **Adatta** mantiene le proporzioni e mostra l'intera figura, senza ritagliare assi, legenda o titoli.
  **Ingrandisci** apre l'anteprima ingrandita; con Esc, la X o **Riduci** si torna alla stessa riga e al
  focus, senza cambiare spunte né selezione.
- Con **Sfondo trasparente** un controllo a scacchi discreto segna la trasparenza solo nel widget (non nel
  file esportato); resta chiaro anche nel tema scuro perché i grafici esportati hanno inchiostro scuro.
- Cambiare cartella non ridisegna l'anteprima; anche le spunte non la ridisegnano. Solo riga, contenuto,
  misure e opzioni pertinenti la aggiornano.

## Errori e limiti

- Una figura non calcolata, importata o un layout incompleto restano non esportabili (voce disabilitata, con
  il motivo nell'elenco e nel tooltip); cliccandone la riga il pannello mostra il motivo tradotto e cancella
  l'immagine precedente, senza cambiare la riga corrente. Con una richiesta non valida (per esempio una
  larghezza non numerica o fuori intervallo) il motivo è mostrato e l'immagine precedente è cancellata.
- Se fallisce solo il disegno dell'anteprima, il pannello lo dichiara; validazione del lotto, riepilogo e
  pulsante **Esporta** non cambiano. Il file viene sempre prodotto dal renderer vero, non dall'anteprima.
- La risoluzione dell'anteprima dipende dall'area del pannello e dal rapporto del dispositivo, non dal DPI
  finale: un PNG a 600 DPI non alloca l'immagine finale. La composizione reale viene usata con lo stato delle
  figure salvato e ripristinato e una cartella temporanea privata rimossa anche in errore. Non si scrive mai
  nella cartella di destinazione prima di **Esporta**.
- Il disegno è in un unico thread GUI, raggruppato da un timer breve con identificativo di richiesta: i
  cambi rapidi disegnano solo l'ultima riga e le risposte superate vengono scartate. La cache per dialogo è
  limitata per byte e si invalida con contenuto, dimensioni e opzioni.
- Le figure del progetto possono cambiare dimensione con la finestra; per questo l'anteprima e i suoi numeri
  seguono la figura viva e l'esportazione reale. Mostrare un dialogo modale può rifloware il foglio grafico
  attivo: è un comportamento preesistente di Trama, non dell'anteprima.

## Esempio e verifica

Aprire `docs/examples/Anteprima-lotto.alab`, calcolare i tre grafici e aprire **Esporta più figure…**.
L'esempio contiene Salita, Discesa, Curva $ C e il layout Confronto (127 mm, PNG 120 DPI trasparente).

Test: `tests/test_qt_batch_preview.py` (anteprima, cache, errori, zoom, esportazione, 100 riaperture) e i
moduli esistenti di `Esporta più figure…`. Dalla radice:

```sh
python -m unittest discover -s tests -p 'test_qt_batch_*.py'
python -m unittest discover -s tests -p 'test_qt_batch_preview.py'
```
