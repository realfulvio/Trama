# Coordinate parallele

Le **Coordinate parallele** confrontano da **2 a 12 variabili numeriche** sullo stesso grafico disponendo gli assi come colonne verticali parallele. Ogni osservazione diventa una polilinea spezzata che attraversa gli assi nell’ordine scelto dall’utente.

## Aprire l’analisi

* **Nuovo grafico** (`Ctrl+G`) → *Grafici* → **Coordinate parallele**
* **Inserisci → Coordinate parallele…**
* **Ricerca comandi** (`Ctrl+K`) cercando *Coordinate parallele*

Il progetto di esempio riapribile è incluso in [`Coordinate-parallele.alab`](examples/Coordinate-parallele.alab).

## Opzioni dei dati

* **Assi (variabili)**: seleziona da **2 a 12** colonne numeriche. Usa **Sposta su** / **Sposta giù** (o `Alt+Su` / `Alt+Giù` dalla tastiera) per scegliere la sequenza esatta degli assi da sinistra a destra. Tutte le colonne devono contenere almeno un valore finito utilizzabile.
* **Inverti asse**: spunta in modo indipendente qualsiasi asse per invertirne la direzione verticale (minimo in alto, massimo in basso: \(1 - u\)). I valori originali rimangono intatti e le tacche dell’asse si invertono di conseguenza.
* **ID (facoltativo)**: colonna etichetta usata nel report e nel selettore delle osservazioni; eventuali ID identici restano visivamente distinguibili tramite il numero di riga fisica del foglio dati (`Riga sorgente`).
* **Gruppo (facoltativo)**: assegna un colore distinto e **una sola voce di legenda per gruppo**.

## Scala e gestione dei buchi

* **Min–max per variabile (0–1)** *(predefinita)*: normalizza ogni asse tra \(0\) (minimo) e \(1\) (massimo) calcolando gli estremi su **tutti i valori finiti e non esclusi** della colonna (anche su righe dove mancano altre variabili). Le colonne costanti (`min == max`) si posizionano a `0,5` con un’unica tacca al valore costante. Ogni asse mostra le tacche nelle unità originali della variabile.
* **Scala comune (unità originali)**: usa lo stesso intervallo verticale globale in unità originali su tutti gli assi e indica chiaramente la modalità nella testata del grafico.
* **Celle mancanti ed escluse**: i valori mancanti e le celle escluse non influenzano gli estremi, non vengono interpolati e **spezzano** la polilinea esattamente sul gap; un valore isolato senza vicini adiacenti viene disegnato come marcatore visibile. Le righe con meno di 2 valori validi finiscono nella scheda **Righe scartate**.

## Limite di visualizzazione, interazione e report

* **Limite di visualizzazione (linee)** *(predefinito `2000`)*: quando le osservazioni utilizzabili superano la soglia impostata, il grafico seleziona un campione deterministico e rappresentativo di tutti i gruppi segnalandolo chiaramente sotto il titolo.
* **Selezione interattiva**: fai clic su una linea o un punto sul grafico, oppure scegli un’osservazione nel menu a tendina della barra inferiore, per evidenziarla con i suoi valori originali **senza ricalcolare** gli estremi degli assi (`Esc` rimuove l’evidenziazione).
* **Report completo**: la scheda **Dati delle coordinate parallele** riporta tutte le osservazioni utilizzabili in formato lungo con riga sorgente, ID, gruppo, ordine asse, variabile, valore originale e posizione normalizzata, preservando la precisione numerica completa nella copia e nell’esportazione CSV/Excel. Le modifiche solo estetiche tramite **Ispettore grafico** non ricalcolano i dati.
