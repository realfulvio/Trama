# Varianze appaiate di Pitman–Morgan

**Analizza → Confronto tra gruppi → Varianze appaiate di Pitman–Morgan**, subito dopo il test esatto dei segni. Confronta la variabilità di due misure sulla stessa riga. Gli altri test appaiati restano invariati.

L’inferenza assume coppie indipendenti e normalità bivariata. L’accoppiamento segue la riga anche se l’identificativo è ripetuto. Si scarta solo una coppia incompleta o esclusa, e il foglio Scarti dice perché. Testo o infinito in una cella inclusa sono un errore. Servono almeno tre coppie.

## Statistica

S = X + Y e D = X − Y, dopo aver centrato le due colonne. r è la correlazione di Pearson tra S e D. t = r √((n − 2) / (1 − r²)) su n − 2 gradi di libertà: il fattore si ricava dal determinante, senza sottrarre r² da 1. Le code usano la funzione di ripartizione e la sopravvivenza della t. Il p bilaterale è il doppio della coda più piccola, al massimo 1.

Il rapporto è la varianza campionaria di X divisa per quella di Y, con il divisore n − 1. Se Y non varia e X sì, il rapporto resta vuoto. Se X non varia e Y sì, il rapporto è 0.

Scambiare le colonne cambia il segno di t, rende reciproco il rapporto e scambia le due code unilaterali. Il p bilaterale non cambia. Una traslazione diversa per colonna, o uno stesso fattore di scala, non spostano t.

## Quando non c’è inferenza

Se una colonna è costante, se le somme o le differenze sono costanti, o se le due misure non hanno rango pieno, restano n, gli scarti, le varianze, il rapporto e i gradi di libertà. r, t e le tre p restano vuoti. Il rango si giudica dopo il centramento e un fattore di scala comune, non con una soglia sul determinante che dipende dalle unità.

Il grafico mette S in ascissa e D in ordinata. I punti tornano alla riga sorgente. La retta descrittiva c’è quando la somma varia; se la somma è costante, la retta non viene disegnata. Aprire il grafico non ricalcola il test.

Il progetto di esempio è [examples/Pitman-Morgan.alab](examples/Pitman-Morgan.alab).
