# Stima di Hodges–Lehmann per Mann–Whitney

**Analizza → Mann–Whitney** può aggiungere la stima di Hodges–Lehmann a due campioni. L’opzione resta spenta finché non viene chiesta. Una ricetta salvata senza la chiave resta spenta. Statistica, valore p, ranghi, identità delle righe, grafici ed esportazioni di Mann–Whitney restano uguali.

In **Opzioni**, **Stima di Hodges–Lehmann** è spenta in modo predefinito. Il livello bilaterale è 90%, 95% o 99%, e 95% è il valore predefinito. Il livello è disponibile solo mentre la stima è accesa. La direzione è il primo gruppo meno il secondo, con i nomi dei gruppi nell’ordine di comparsa. La stima assume una traslazione: una distribuzione è l’altra spostata di una costante. È la mediana di tutte le differenze fra i due gruppi, ripetizioni comprese. Non è la differenza fra le due mediane campionarie. Il verso del valore p non cambia l’intervallo, che resta bilaterale.

Il foglio facoltativo riporta i gruppi, le due numerosità, il numero di differenze, la stima, il livello richiesto, i limiti, la copertura effettiva, l’indice critico e l’esito. Griglia, copia e CSV conservano tutte le cifre memorizzate. Il foglio non elenca le coppie e l’opzione non aggiunge un grafico.

L’intervallo esatto si calcola solo se le osservazioni unite non hanno pareggi e se le osservazioni sono al massimo 60. L’indice critico è il più grande c con P(U ≤ c) ≤ α/2. Con le differenze in ordine crescente, i limiti sono le statistiche d’ordine c+1 e M−c. Se ci sono pareggi, se le osservazioni superano 60, o se nessun indice è ammissibile, la stima resta e i limiti restano vuoti, con il motivo. Sono limiti di questa versione. I pareggi non significano che nessun metodo possa dare un intervallo.

Una ricetta storica di Mann–Whitney conserva il test originale e il foglio originale. Accendere la stima aggiunge solo il foglio nuovo e non introduce l’opzione Valore p.

## Esempio

Apri il [progetto di esempio](examples/Zeta-Alfa-hodges-lehmann.alab) e seleziona il foglio Hodges–Lehmann.

Zeta vale 9, 16, 4, 11, 6 e 20. Alfa vale 1, 8, 2, 12, 5, 7, 3 e 14. Zeta compare per primo. La stima di Zeta meno Alfa è 4. L’intervallo al 95% va da −3 a 12, con indice critico 8 e copertura effettiva circa 0,957. Il valore p di Mann–Whitney può restare sopra 0,05 mentre l’intervallo descrive lo spostamento: l’intervallo dice quanto differiscono i gruppi, il test dice se uno spostamento nullo resta plausibile. Scambiare i gruppi cambia il segno della stima e inverte i limiti.
