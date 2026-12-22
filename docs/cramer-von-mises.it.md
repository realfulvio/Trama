# Cramér–von Mises per due campioni

**Analizza → Confronto tra gruppi → Cramér–von Mises per due campioni**, subito dopo Anderson–Darling. Confronta due campioni indipendenti. Gli altri test del menu restano invariati.

L’ipotesi nulla è che le due distribuzioni siano uguali. Il formato largo usa due colonne numeriche: un vuoto o un’esclusione in una colonna non scarta l’altra. Il formato lungo usa una risposta e un fattore con esattamente due livelli inclusi e scarta la riga se manca la risposta o il gruppo. Ogni scarto è elencato con la riga sorgente e il motivo.

## Statistica

I valori finiti si ordinano una volta. Per ogni valore distinto t, alla fine del blocco di pareggi, Fa e Fb sono le funzioni di ripartizione a destra e h è la molteplicità nel campione riunito. T = n·m/N² × Σ h·(Fa − Fb)², con N = n + m. Non si usano i midrank. Il numeratore è intero; T è quel rapporto. Scambiare i campioni cambia solo il segno della differenza Fa − Fb.

Senza pareggi, T e il p esatto coincidono con `scipy.stats.cramervonmises_2samp` (SciPy 1.18.1). Con i pareggi fa fede la ripartizione a destra di questo contratto, non SciPy.

## Code

La coda è quella superiore, pareggi inclusi, sulle assegnazioni degli N indici che tengono n fisso. Entro 200.000 assegnazioni il p è esatto: superamenti / totale. Il conteggio si ferma appena il prodotto supera la soglia, senza costruire le combinazioni. Esatto esplicito oltre la soglia mostra il limite e lascia p vuoto. Automatico passa a Monte Carlo e lo scrive nella nota. Monte Carlo esplicito usa B da 99 a 99.999, predefinito 999, con seme intero salvato: p = (superamenti + 1) / (B + 1). Non si costruisce una matrice B × N. Annulla scarta il risultato parziale.

Se tutti i valori sono uguali, T = 0 e p = 1, con il metodo effettivo Degenerato, anche oltre il budget. Il grafico, il colore e la legenda non ripetono le permutazioni: la coda resta in cache finché non cambiano i valori inclusi o i parametri del calcolo.

Il grafico mostra le due ripartizioni a gradini (`steps-post`) e i salti. Il suggerimento del punto riporta il salto.

Il progetto di esempio è [examples/Cramer-von-Mises.alab](examples/Cramer-von-Mises.alab).
