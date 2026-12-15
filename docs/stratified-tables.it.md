# Tabelle 2×2 stratificate

Analizza → Tabelle 2×2 stratificate, subito dopo Tabella di contingenza. L'analisi tiene una tabella 2×2 per strato. Non è una tabella aggregata e non è un confronto di curve di sopravvivenza.

L'odds ratio è lo stimatore di Mantel–Haenszel, Σ(ad/n) / Σ(bc/n), senza aggiungere 0,5. Zero è un valore finito. Un denominatore zero con numeratore positivo è infinito, e 0/0 è indefinito: il numero manca e lo stato dice quale dei due. Scambiare i gruppi scambia le righe, la mini-tabella, le etichette e la frase che dice che cosa significa OR > 1.

Sotto l'ipotesi nulla il conteggio degli eventi fra gli esposti è ipergeometrico a margini fissi. T è la somma di quei conteggi. Uno strato con un solo conteggio ammesso, anche uno strato di un solo soggetto, sposta T e la media, ha varianza 0 ed è nominato nel foglio degli strati. Con varianza positiva, Z = (T − ΣE) / √ΣV e χ² = Z² con 1 grado di libertà. Non c'è correzione di continuità. Le code normali unilaterali usano Z con il segno; una coda superiore piccola non è calcolata come uno meno una funzione di ripartizione.

Il valore p esatto è la convoluzione di quelle masse ipergeometriche. Il p esatto bilaterale somma ogni massa non superiore alla massa osservata, compresi i pareggi. Non è il doppio della coda più piccola. Il foglio della distribuzione condizionale c'è solo quando quell'enumerazione viene eseguita.

La scelta automatica usa la distribuzione esatta finché rientra nel limite, e il chi-quadrato asintotico quando non rientra, e la nota dice perché. Una richiesta esplicita dell'esatto oltre il limite lascia vuoto il p esatto e riporta comunque il chi-quadrato asintotico. I limiti, controllati prima di qualsiasi coefficiente binomiale, sono 10.000 soggetti informativi, 2.000.000 di prodotti fra i pesi nell'ordine delle sorgenti e 20.000 valori nel supporto finale. Le traslazioni deterministiche non entrano in quel bilancio. Annullare non pubblica un risultato parziale.

I conteggi sono una riga per strato: un nome e quattro colonne distinte. La mini-tabella è sempre la riga degli esposti (evento, altro) sopra la riga dei controlli. Una cella vuota non è zero. Frazioni, valori non finiti, una riga che somma a zero, un nome di strato ripetuto o vuoto e un totale sopra 2^53 indicano la riga e il campo. I nomi degli strati sono testo, quindi uno zero iniziale resta.

Le osservazioni sono una riga per soggetto, con strato, gruppo ed esito. Ogni variabile ha due livelli nell'intero foglio; un livello può mancare dentro uno strato, e quella cella è zero. Le righe incomplete e le celle escluse sono contate in un foglio proprio e non diventano un terzo gruppo. Se un livello salvato non è più nei dati, la finestra chiede conferma prima di sostituirlo.

Il riepilogo riporta il numero di strati informativi, T, la sua attesa e la varianza, l'odds ratio e il suo stato, il chi-quadrato, il p asintotico bilaterale, le tre code esatte quando sono state calcolate, il supporto, il metodo e l'orientamento. Copia, griglia e CSV conservano le cifre memorizzate. I numeri mancanti sono celle vuote.

L'esempio riapribile è [Tabelle-stratificate.alab](examples/Tabelle-stratificate.alab).
