# Tracciati XY per replica

Su un foglio XY con le repliche in sottocolonne affiancate, **Tracciati XY per replica** disegna una linea per ogni sottocolonna invece della media con la barra d'errore. Serve quando ogni replica è un soggetto, un pozzetto o una prova che va seguito nel tempo o lungo la dose: si vede chi si stacca dagli altri e dove mancano le misure.

## Dove si trova

* **Analizza → Grafici** (`Ctrl+G`) → *Grafici* → **Tracciati XY per replica**, subito dopo *Serie XY*
* **Inserisci → Tracciati XY per replica…**
* **Ricerca comandi** (`Ctrl+K`), scrivendo *tracciati*

## Dati

* **X**: la colonna X del foglio.
* **Sottocolonne**: l'elenco riporta tutte le sottocolonne Y, scritte come *Serie · Y1*, *Serie · Y2*… Se nel foglio c'è un titolo di sottocolonna, compare dopo il trattino. Si possono spuntare sottocolonne di serie diverse; ne servono almeno due.

Le scelte sono legate all'identità della colonna, non al nome. Se rinomini una sottocolonna o sposti le colonne, il grafico continua a seguirla. Se la cancelli, il grafico la segnala come mancante e disegna le altre. Una colonna nuova con lo stesso nome è un'altra colonna e non prende il suo posto.

Un foglio con valori riassuntivi (media con DS, SEM o N, estremi superiore e inferiore) non ha repliche da seguire: il dialogo lo spiega e propone *Serie XY*. Lo stesso vale per un foglio con una sola sottocolonna per serie.

### Dare un nome alle repliche in Classica Qt

Apri **Cambia → Formato tabella dati…**. Se aumenti il numero di repliche per serie, puoi assegnare subito i nuovi nomi nella scheda **Titoli delle sottocolonne**. Lascia attiva l'opzione dei titoli comuni per usare gli stessi nomi in tutte le serie. Disattivala per modificarli separatamente.

Seleziona la prima riga e incolla una riga o una colonna di titoli. Taglia, Copia e Incolla funzionano anche con Ctrl+X, Ctrl+C e Ctrl+V. Ad esempio, puoi incollare `001`, `002` e `003` da tre celle di un foglio di calcolo. Gli zeri iniziali restano visibili. Se i titoli superano lo spazio disponibile, la griglia resta invariata.

Controlla l'anteprima nella prima scheda. **OK** applica titoli e numero di repliche insieme. Puoi annullare la modifica in un solo passo. **Annulla** chiude il dialogo senza modificare il foglio.

## Come si collegano i punti

* I punti di una sottocolonna si uniscono nell'ordine delle righe del foglio. Le X uguali restano tutte, niente viene mediato né riordinato: se ordini il foglio, cambia l'ordine dei tratti.
* Una X mancante o esclusa interrompe tutti i tracciati in quella riga. Una Y mancante o esclusa interrompe solo il suo.
* Un punto rimasto solo tra due interruzioni viene disegnato comunque.
* Su un asse logaritmico i valori non maggiori di 0 non si possono disegnare e interrompono il tracciato; un avviso lo dice.

## Opzioni

* **Disegno**: *Punti e linee* (predefinito) oppure *Linee, punti solo dove un valore è isolato*.
* **Voci della legenda mostrate**: togliendo la spunta il tracciato non viene disegnato ma resta nel foglio dei valori, con *Nel grafico* = No.

Ogni tracciato prende il colore della sua serie e un simbolo diverso per posizione (Y1 cerchio, Y2 quadrato…). Colori, simboli e linee si cambiano da **Formato grafico** come per le serie XY. Se due sottocolonne della stessa serie hanno lo stesso titolo, in legenda compare anche la posizione: *Controllo · Misura (Y1)*.

## Valori delle repliche

Il foglio dei risultati **Valori delle repliche** ha una riga per ogni punto disegnato: riga del foglio, titolo di riga, serie, replica, sottocolonna, X, Y, numero del tratto e *Nel grafico*. X e Y sono quelli del foglio con tutte le cifre; `Ctrl+C` copia i valori memorizzati.

## Dal grafico al foglio e ritorno

Con **Affianca foglio sorgente** il foglio dati compare accanto al grafico: un clic su una riga evidenzia i suoi punti, un clic su un punto seleziona la sua riga. Funziona anche con titoli di riga ripetuti, perché ogni punto ricorda la riga da cui viene. **Esplora punti** (`Ctrl+Alt+I`) elenca i punti sovrapposti.

## Ricalcolo, export e progetto

Il grafico si ricalcola dopo modifiche, esclusioni, ordinamenti e Annulla/Ripeti. Un titolo di sottocolonna cambiato nel foglio arriva in legenda al ricalcolo successivo. PNG, SVG e PDF conservano le interruzioni delle linee e i punti isolati. Il grafico si mette nei layout come gli altri. Il progetto salva sottocolonne scelte, disegno e voci nascoste; i progetti già esistenti si aprono come prima.
