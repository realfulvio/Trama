# Punti collegati per coppie (`Paired dot plot`)

Il grafico **Punti collegati per coppie** (`Paired dot plot`), disponibile in **Inserisci → Punti collegati per coppie…** (accanto al grafico a cascata), **Nuovo grafico** (`Ctrl+G`), **Analizza → Grafici**, ricerca rapida comandi e Galleria, rappresenta in orizzontale due misure appaiate («prima e dopo») collegate da un segmento per ogni osservazione valida.

Ogni riga conserva la propria identità di foglio anche quando due soggetti condividono la stessa etichetta (ad esempio `001` su più righe). Il foglio dati di origine non viene mai riordinato né modificato.

## Scheda Dati

- **Etichetta** (`Label`, facoltativa): colonna testuale usata per annotare le righe, preservando zeri iniziali (`001`, `06`) e caratteri Unicode (`Δ`, `Ω`). Se omessa o vuota su una riga, viene usato il numero di riga sorgente a partire da 1.
- **Prima misura** (`First`) e **Seconda misura** (`Second`): due colonne numeriche distinte. Il pulsante **Scambia** (`Swap`) inverte contemporaneamente le due colonne e le relative etichette di legenda.
- **Legenda prima misura** / **Legenda seconda misura**: propongono automaticamente i titoli delle colonne scelte e producono un’unica legenda per le due misure.
- **Riepilogo in tempo reale**: prima di applicare, il dialogo mostra il numero di coppie valide e scartate, distinguendo i motivi (`Esclusa`, `Mancante`, `Non finito`). Se non resta alcuna coppia valida o la selezione non è valida, il problema viene segnalato prima dell’applicazione senza creare grafici vuoti.

## Scheda Aspetto e leggibilità

- **Ordinamento** (`Sort order`):
  - **Ordine del foglio** (`Worksheet order`)
  - **Differenza crescente** (`Difference ascending`)
  - **Differenza decrescente** (`Difference descending`)
  - **Valore assoluto della differenza decrescente** (`Absolute difference descending`)
  - A parità di valore, l’ordinamento è sempre stabile secondo l’ordine attuale del foglio.
- **Mostra delta a destra** (`Show delta`): mostra facoltativamente il valore esatto di $\text{Seconda} - \text{Prima}$ a destra di ogni riga.
- **Guida verticale allo zero** (`Zero guide`): aggiunge facoltativamente una linea tratteggiata verticale sullo zero.
- **Anteprima**: si aggiorna in tempo reale senza creare alcun risultato né modificare il progetto.
- **Stile e valori identici**: due colori e due forme distinguibili anche in scala di grigi (cerchio pieno scuro e rombo chiaro con bordo scuro), con il segmento disegnato sotto i marcatori e nessun rumore artificiale sui valori. Quando prima e seconda misura coincidono ($\Delta = 0$), i marcatori diventano un anello esterno e un punto concentrico interno, entrambi visibili sullo stesso valore esatto.
- **Etichette lunghe**: le etichette lunghe vengono troncate con `…` solo sull’asse per preservare l’area di disegno, mentre restano leggibili per intero al passaggio del puntatore, nel banner di selezione e nella tabella collegata.

## Tabella collegata, salto alla riga sorgente e grandi insiemi (> 50 coppie)

- **Tabelle del risultato**:
  - **`Coppie`** (`Pairs`): `Riga sorgente`, `Etichetta`, `Prima`, `Seconda`, `Delta (Seconda − Prima)` e `Posizione` (1 in alto), a piena precisione `float64`.
  - **`Righe scartate`** (`Skipped`): elenca in ordine di riga sorgente le coppie omesse e il relativo motivo (`Esclusa`, `Mancante`, `Non finito`). Se manca un valore o una delle due celle è esclusa, viene omessa l’intera coppia. I filtri di sola vista restano separati dalle esclusioni.
  - **`Impostazioni`** (`Settings`): riepiloga colonne, ordinamento, conteggi e intervallo visualizzato.
- **Salto alla riga sorgente**: un clic seleziona una coppia e ne mostra tutti i dettagli; un doppio clic sul punto (o sulla riga della tabella) oppure il comando **Vai alla riga sorgente** seleziona la riga esatta nel foglio dati usando l’identità persistente della riga (anche dopo riordino, rinomina o etichette duplicate). Se l’origine non è più risolvibile (riga o foglio rimosso, risultato congelato), il comando viene disattivato.
- **Finestra di righe oltre 50 coppie**: con più di 50 coppie viene proposta una finestra con riga iniziale e numero di righe (predefinito 1–50), sempre indicata nel sottotitolo del grafico e nelle esportazioni (`PNG`, `SVG`, `PDF`). L’intera tabella resta integra e i comandi **Prima / Prec. / Succ. / Ultima** consentono di raggiungere l’ultima riga senza ricalcolare i dati. La scala numerica orizzontale rimane identica su tutte le finestre. Il disegno usa collezioni Matplotlib (`LineCollection` e `PathCollection`), così il numero di oggetti disegnati dipende solo dalla finestra e non dal totale delle righe.
- **Cronologia, stile e layout**: **Applica** registra un solo passo in Annulla/Ripeti; **Annulla** non lascia modifiche; **Modifica parametri** riapre gli stessi valori; i cambi di stile nell’Ispettore grafico non ricalcolano i dati; i layout collegati seguono gli aggiornamenti.

## Esempio e verifica

- Progetto di esempio riapribile: `docs/examples/Punti-collegati-coppie.alab`
- Test unitari e Qt:
  ```sh
  python -m unittest tests.test_dumbbell_plot tests.test_qt_dumbbell_plot tests.test_catalog
  ```
- Benchmark (50.000 righe, finestra da 50, salto all’ultima finestra e cambio colore):
  ```sh
  python tests/bench_dumbbell_plot.py
  ```
- Smoke Qt isolato:
  ```sh
  python -m trama_qt --smoke /tmp/trama-dumbbell-smoke --only qt-dumbbell-plot
  ```
