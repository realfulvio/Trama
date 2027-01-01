# Stima appaiata di Hodges–Lehmann per Wilcoxon

**Analizza → Wilcoxon per ranghi con segno** può aggiungere la stima appaiata di Hodges–Lehmann. L’opzione resta spenta finché non viene chiesta. Una ricetta salvata senza la chiave resta spenta. Statistica, valore p, ranghi, identità delle righe, grafici ed esportazioni di Wilcoxon restano uguali.

In **Opzioni**, **Stima appaiata di Hodges–Lehmann** è spenta in modo predefinito. Il livello bilaterale è 90%, 95% o 99%, e 95% è il valore predefinito. Il livello è disponibile solo mentre la stima è accesa. La direzione è Prima meno Seconda. La stima usa ogni coppia completa, differenze nulle comprese, anche quando il test scarta quegli zeri. È la mediana delle medie di Walsh `(d_i + d_j) / 2` con `i ≤ j`. Non è la mediana delle differenze grezze. Il metodo del valore p e un’ipotesi unilaterale non cambiano l’intervallo, che resta bilaterale.

Il foglio facoltativo riporta il numero di coppie, il conteggio degli zeri, la convenzione sugli zeri usata dal test, il numero di medie di Walsh, la stima, la mediana grezza, il livello richiesto, i limiti, la copertura effettiva, l’indice critico, il metodo dell’intervallo e l’esito. Griglia, copia e CSV conservano tutte le cifre memorizzate. Il foglio non elenca le medie e l’opzione non aggiunge un grafico.

L’intervallo esatto si calcola solo con al massimo 60 coppie, differenze tutte non nulle, valori assoluti distinti e medie di Walsh distinte. S è la somma di un sottoinsieme uniforme dei ranghi da 1 a n. L’indice critico è il più grande c con `2 P(S ≤ c) ≤ 1 − livello`. Con le medie di Walsh in ordine crescente, numerate da 1, i limiti sono le statistiche d’ordine c+1 e N−c. La copertura raggiunta è `1 − 2 P(S ≤ c)`. Se nessun indice è ammissibile, se è presente uno zero, se i valori assoluti o le medie di Walsh sono in pareggio, o se le coppie superano 60, la stima resta e i limiti restano vuoti, con il motivo. Un campione troppo piccolo è distinto da un campione oltre il limite. Sono limiti di questa versione. Non significano che nessun metodo possa dare un intervallo. Non viene sostituito un intervallo approssimato.

Se ogni differenza è nulla, la stima vale zero. Se non c’è alcuna coppia completa, resta l’errore originale di Wilcoxon. Una ricetta storica di Wilcoxon conserva il test originale e il foglio originale. Accendere la stima aggiunge solo il foglio nuovo e non introduce l’opzione Valore p.

## Esempio

Apri il [progetto di esempio](examples/Prima-Seconda-wilcoxon-walsh.alab) e seleziona il foglio Hodges–Lehmann appaiato.

Prima vale −53, −29, −27, −8, 29, 30, 70, 156, 200 e 210. Seconda vale 10 su ogni riga. Le differenze sono Prima meno Seconda. La stima è 41,5. La mediana grezza delle differenze è 19,5. L’intervallo al 95% va da −27,5 a 110, con indice critico 8 e copertura effettiva 0,951171875. Scambiare le colonne cambia il segno della stima e inverte i limiti.
