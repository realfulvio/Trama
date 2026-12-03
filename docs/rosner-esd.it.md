# Test ESD generalizzato di Rosner

**Analizza → Elaborazione dati → Test ESD generalizzato di Rosner**, accanto a Identifica outlier. Una o più colonne numeriche. I sospetti massimi `r` sono 3 e alfa è 0,05, salvo modifica. Alfa si applica separatamente a ogni colonna. La procedura assume valori approssimativamente normali. Non c'è un valore p globale e non c'è un grafico.

Al passo i, con m valori ancora nella colonna, R è la massima distanza assoluta dalla media divisa per la deviazione standard campionaria. A parità di distanza viene scelta la riga sorgente precedente. La soglia è la lambda di Rosner, con la coda superiore di Student ad alfa / (2m) e m − 2 gradi di libertà. Si calcolano tutti i passi richiesti. Le righe segnalate arrivano fino all'ultimo passo che supera la propria soglia, compresi i passi precedenti che non la superavano. Le soglie sono più accurate da N = 25. Una colonna richiede almeno 15 valori finiti e r deve stare fra 1 e min(50, floor(N/4)). r non viene mai abbassato: quella colonna riporta il proprio stato e le altre proseguono.

Una colonna costante dall'inizio riporta Costante e nessun passo. Una deviazione standard campionaria nulla in seguito ferma la colonna, conserva i passi già calcolati e riporta Resto costante. I mancanti si ignorano. Una cella esclusa è scartata e non è anche mancante. Il foglio sorgente, esclusioni comprese, non viene modificato. I filtri di sola vista non si applicano. **Mostra la riga sorgente** seleziona la riga del foglio del passo o dell'osservazione segnalata corrente. Il colore di stato sta dietro alle parole dello stato.

Media e deviazione standard si calcolano dopo aver sottratto il primo valore ammesso, così una traslazione non decide l'estremo. Un riscalamento positivo lascia invariati R e lambda. Un cambiamento solo di presentazione non ricalcola il risultato.

Il progetto di esempio è [examples/Rosner-ESD.alab](examples/Rosner-ESD.alab). Le ricette restano in inglese. Le schermate fuori schermo del dialogo e dei tre fogli, in italiano e in inglese e nei due temi, sono in [examples/rosner-esd](examples/rosner-esd).
