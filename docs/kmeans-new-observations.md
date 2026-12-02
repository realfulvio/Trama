# K-means: nuove osservazioni

Le **nuove osservazioni** sono righe di un altro foglio di lavoro assegnate ai gruppi di un **K-means** già stimato.
Ogni riga va al **centro finale più vicino**, con la distanza e la scala delle colonne scelte per il fit. Le nuove righe
**non cambiano mai il fit**: centri, gruppi delle righe di stima, somme dei quadrati e report vengono solo dal foglio
dell'analisi.

## Come si usa (Classica)

1. Apri il foglio con i dati di stima e scegli **Analisi → Analizza dati… → K-means**.
2. Nelle schede **Dati**, **Opzioni** e **Output** imposta variabili, numero di gruppi, scala, distanza e algoritmo
   come sempre.
3. Nella scheda **Nuove osservazioni**:
   - attiva **Assegna nuove osservazioni**;
   - scegli il **Foglio delle nuove osservazioni** (un altro foglio di dati del progetto);
   - nella mappa associa a ogni **variabile** del K-means una **colonna** del foglio. Le colonne con lo stesso nome
     vengono proposte; ogni altra associazione è esplicita. L'ordine delle colonne del foglio non conta. La colonna
     **Controllo** segnala subito *Non assegnata*, *Colonna assente* o *Assegnata due volte*, e OK resta bloccato con
     il fuoco sulla prima riga da correggere;
   - facoltativo: la **Colonna etichette** (per esempio `id`) e **Riporta le distanze da ogni gruppo**.
4. **Esegui analisi**.

Tab passa da un controllo all'altro anche dentro la mappa, Invio conferma il dialogo, Esc lo chiude senza modifiche,
F1 apre le scorciatoie da tastiera. La scheda c'è solo per **K-means**, non per la selezione del numero di gruppi.

## Che cosa si ottiene

- **Assegnazione delle nuove osservazioni**: una riga per ogni riga non vuota del foglio, con **Riga di origine**
  (posizione nel foglio, da 1), **Identità di riga** (l'identità stabile della riga, che non cambia se le righe vengono
  spostate), l'eventuale **Etichetta**, il **Gruppo**, la **Distanza** dal suo centro, il **Secondo gruppo** più
  vicino, la **Seconda distanza**, il **Margine** (seconda distanza meno distanza) e l'**Esito**. Due righe con la
  stessa etichetta restano due righe distinte.
- Una riga con un valore mancante, escluso o non numerico in una colonna associata resta nella tabella senza gruppo, e
  l'esito nomina la variabile e la colonna (per esempio *Valore mancante in "X" (colonna "misura_x")*). Con la distanza
  **coseno** un vettore nullo, e con la **correlazione di Pearson** una riga costante, restano senza gruppo con il loro
  motivo; le altre righe si assegnano normalmente. Se una distanza supera l’intervallo numerico, l’esito lo segnala e la riga resta senza gruppo.
- **Modello per le nuove osservazioni**: per ogni variabile la colonna letta, la **traslazione** e il **divisore** della
  scala e i centri dei gruppi nelle **unità originali**.
- **Regola per le nuove osservazioni**: regola, distanza, scala, trattamento dei pareggi, quante righe sono state
  assegnate, pari o non assegnate e quante righe di stima non stanno nel gruppo del loro centro più vicino.
- Con **Riporta le distanze da ogni gruppo**: **Distanze delle nuove osservazioni**, la distanza di ogni riga da ogni
  centro.

Le distanze **non sono probabilità** e Trama non ne calcola. Tutte le cifre memorizzate si vedono a schermo e Copia le
scrive per intero.

## Il calcolo

Per ogni riga completa `z = (x − traslazione) / divisore`, con la scala del fit: nessuna (0 e 1), centrata (le medie
delle righe di stima complete) o standardizzata (le medie e le deviazioni standard campionarie, n − 1). I centri sono
quelli finali del fit, nella stessa scala e nell'ordine in cui il fit li ha memorizzati: non vengono riletti dalle cifre
arrotondate della griglia. La distanza è quella del fit: **Euclidea** (la distanza, non il suo quadrato),
**Manhattan**, **coseno** (1 − cos) o **correlazione di Pearson** (1 − r).

- **Pareggio**: se due gruppi hanno esattamente la stessa distanza calcolata, la riga va al primo nell'ordine del fit,
  l'esito è *Pari* e restano entrambe le distanze.
- **Un solo gruppo**: secondo gruppo, seconda distanza e margine sono vuoti.
- **Hartigan–Wong**: il fit colloca le righe di stima con trasferimenti che minimizzano la somma dei quadrati euclidea
  entro i gruppi, quindi una riga di stima può stare in un gruppo il cui centro non è il più vicino. Le nuove righe
  seguono comunque la regola del centro più vicino, e la tabella della regola dice quante righe di stima fanno
  eccezione.

## Ricalcolo, Annulla e progetti

- Se modifichi **solo il foglio delle nuove osservazioni** si ricalcola l'assegnazione con il fit già fatto (nessun
  nuovo K-means).
- Se modifichi il **foglio di stima**, o un'impostazione del fit, il K-means si stima di nuovo **una volta**.
- I progetti che usano il secondo foglio richiedono il formato ALAB 42. Le versioni precedenti di Trama segnalano che il formato del progetto non è supportato.
- Annulla/Ripeti di una modifica ai dati riporta l'assegnazione allo stato precedente in un passo.
- Un calcolo annullato, un errore o un cambio di progetto non lasciano risultati parziali.
- La ricetta (foglio, mappa, etichette, distanze per gruppo) si salva nel `.alab` e si riapre identica. Se rinomini il
  foglio delle nuove osservazioni la ricetta segue il nuovo nome. Se una colonna associata sparisce, o il foglio viene
  eliminato, il dialogo lo mostra come *(mancante)* e chiede una nuova associazione prima di calcolare.
- Un K-means salvato senza questa opzione non acquista nessuna chiave nuova e dà gli stessi risultati di prima.

## Limiti

Fino a 1.000.000 di righe nel foglio delle nuove osservazioni. La tabella delle distanze da ogni gruppo ha al massimo
5.000.000 di celle (righe × gruppi): il limite si controlla prima di allocarla. Le nuove osservazioni non compaiono nel
grafico del K-means.

## Come verificare

- `python -m unittest tests.test_kmeans_new_observations` confronta Trama con l'oracolo euclideo indipendente
  (`tests/data/kmeans_new_observations/atteso.csv`, nessuna scala, centrata e standardizzata), con le definizioni
  elementari di Manhattan, coseno e Pearson e, se installato, con scikit-learn.
- `docs/examples/K-means-nuove-osservazioni.alab` si riapre con i due fogli e la mappa.
- `python tests/bench_kmeans_new_observations.py` misura 50.000 righe nuove × 6 variabili con k = 8.
