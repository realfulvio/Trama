# Etichette dei punti con titolo di riga nei grafici raggruppati

Le serie di un grafico raggruppato possono mostrare accanto a ogni barra o simbolo il testo letterale della colonna **Titolo di riga** della riga di origine nella tabella di lavoro.

In **Formato grafico → Aspetto → Globale → Seleziona serie…** scegli, ad esempio, **Pari** per modificare la seconda e la quarta serie di un grafico a quattro serie. Il contatore mostra quante serie riceveranno le modifiche. Puoi attivare i titoli di riga per la selezione o cambiare un solo attributo delle barre d’errore. Per tornare a una serie, sceglila nel selettore.

## Come attivarle

1. Apri **Formatta grafico** dal menu o dalla barra del grafico raggruppato.
2. Nella scheda **Aspetto**, seleziona la serie desiderata nell’elenco dei data set (oppure con i pulsanti `<` / `>`).
3. Apri la sezione **Opzioni aggiuntive** e attiva **Etichetta ogni punto con il titolo di riga** (inizialmente disattivata per ogni serie).
4. Facoltativamente imposta:
   - **Colore etichette**: vuoto usa automaticamente il colore testo del tema attivo (**Auto**); accetta qualsiasi colore esadecimale o nominale valido.
   - **Limite massimo etichette**: numero massimo di etichette disegnate sulla serie (predefinito `250`, massimo `1000`). Quando il numero di punti etichettabili supera il limite, l’eventuale troncamento viene segnalato nell’anteprima e nell’avviso del grafico.
5. Usa **Anteprima** per verificare il risultato e **OK / Applica** per confermare (con supporto completo per **Annulla**, **Ripeti** e salvataggio in progetto `.alab`).

## Stili e posizionamento supportati

- **Barre affiancate**, **Barre sovrapposte**, **Barre in pila (Stacked)** e **Barre in pila 100%**: le somme positive e negative mantengono totali separati; le etichette sono ancorate all’estremità esterna di ciascun segmento con margine tipografico adeguato al verso positivo/negativo e all’orientamento **Verticale** o **Orizzontale**.
- **Impilamento per serie** (*Impila sulla precedente* e *Impila fino al cambio dell’asse valori*): segue l’effettiva posizione accumulata dell’artista disegnato.
- **Centro e intervallo** e **Linea e simboli** (anche misti per singola serie): ancora i testi sul centro o simbolo della serie. La lunghezza e la direzione delle barre di errore non spostano mai l’ancoraggio.
- **Asse Y destro e scale logaritmiche**: ogni serie etichettata usa il proprio asse e la propria scala effettiva, incluse barre logaritmiche verso il basso rispetto alla baseline.
- **Limiti manuali degli assi**: i limiti impostati dall’utente non vengono alterati; i testi fuori dall’area visibile vengono esclusi in fase di disegno, e le serie nascoste nascondono anche le proprie etichette.

## Comportamento dei testi e identità di riga

- I titoli vengono resi come **testo letterale** (`$`, caratteri Unicode e lettere accentate come `R$2`, `Dose $5`, `Caffè α` non vengono interpretati come formule matematiche).
- Ogni punto è associato alla **riga di origine** della tabella: spostamenti di righe, ordinamenti, esclusioni e ridenominazioni aggiornano le etichette in modo coerente anche in presenza di titoli di riga duplicati, righe con repliche o valori mancanti.
- Le celle senza titolo di riga non producono etichetta. I valori numerici della tabella risultati **Graph data** restano invariati.

## Quando l’opzione non è disponibile

- Stili raggruppati aggregati o privi di corrispondenza 1 a 1 per categoria (**Punti individuali** e **Intervallo mobile**).
- Tabelle prive di una colonna **Titolo di riga** o con tutti i titoli inclusi vuoti.
- Nel riquadro laterale **Ispeziona grafico → Etichette**, le serie raggruppate mostrano un avviso informativo che rimanda a **Formatta grafico → Aspetto → Opzioni aggiuntive**.

## Progetto di esempio e script di benchmark

- Progetto `.alab` riapribile: `docs/examples/Etichette-righe-grafici-raggruppati.alab`
- Script di benchmark su 10.000 categorie (limiti temporanei in memoria per stress test): `tests/bench_grouped_row_labels.py`
