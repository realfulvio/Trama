# Studio del sistema di misura (Gage R&R)

Scegli **Analisi → Studio del sistema di misura (Gage R&R)…** (nella finestra delle analisi è sotto **Esplorazione e sintesi dei dati**, subito dopo le carte di controllo) per capire quanta parte della variabilità osservata viene dallo strumento e da chi misura, e quanta dai pezzi. Lo studio è incrociato: ogni operatore misura ogni pezzo lo stesso numero di volte.

Pezzi e operatori sono fattori casuali. Le componenti della varianza vengono dall’ANOVA a due vie con le medie quadratiche attese; non c’è metodo delle medie e dei range.

L’analisi scrive sette fogli (Disegno, Righe omesse, ANOVA, Componenti della varianza, Medie, Riepilogo, Impostazioni) e aggiunge due grafici collegati: le componenti e l’interazione pezzo × operatore. Il foglio di lavoro viene solo letto: nessuna cella viene riempita, corretta o spostata.

## Un esempio

`docs/examples/Gage-RR.alab` contiene il foglio `Misure` (sorgente `tests/data/gage_rr/dati/incrociato.csv`): 3 pezzi, 2 operatori, 2 ripetizioni, 12 misure. Ci sono due studi: uno con interazione, k = 6 e limiti di specifica 80 e 120; uno additivo con k = 5,15 e senza limiti.

Con il modello con interazione:

| Sorgente | GL | SS | MS | F | p |
|---|---|---|---|---|---|
| Pezzo | 2 | 288 | 144 | 36 | 0.02702702702702703 |
| Operatore | 1 | 48 | 48 | 12 | 0.07417990022744854 |
| Pezzo × operatore | 2 | 8 | 4 | 2 | 0.21599999999999997 |
| Ripetibilità | 6 | 12 | 2 | | |
| Totale | 11 | 356 | | | |

Pezzo e operatore sono provati contro l’interazione, l’interazione contro la ripetibilità. Le componenti valgono: ripetibilità 2, operatore (48 − 4)/6 = 7.333333333333333, interazione (4 − 2)/2 = 1, pezzo (144 − 4)/4 = 35. Ne segue Gage R&R = 10.333333333333334 (DS 3.2145502536643185) su una varianza totale di 45.333333333333336. Il Gage R&R è il 22.794117647058822 % della varianza, il 47.74318553161155 % della variazione di studio e il 48.218253804964775 % della tolleranza (6 · 3.2145502536643185 / 40). Le categorie distinte (ndc) sono 2.

`tests/data/gage_rr/atteso.tsv` contiene 350 valori di cinque casi, calcolati con R da `oracolo.R`; `verifica.py` li confronta con un TSV prodotto dall’adattatore `tests/gage_rr_adapter.py`.

## Dati

Una riga per misura, in formato lungo. Pagina **Dati**:

| Campo | Significato |
|---|---|
| Misura | La colonna numerica. |
| Pezzo | La colonna che identifica il pezzo (testo o numeri). |
| Operatore | La colonna che identifica l’operatore. |
| Replica (facoltativa) | Il numero o il nome della ripetizione. Con questa colonna ogni combinazione deve avere gli stessi identificativi di replica, tutti distinti; senza, si contano le misure valide di ogni combinazione. |
| Identificativo di riga (facoltativo) | Una colonna di nomi delle righe, riportata nelle righe omesse. |

Ogni colonna può avere un solo ruolo. Una misura vuota, esclusa, di testo o non finita, o una riga senza pezzo o senza operatore, resta fuori ed è elencata con il motivo nel foglio Righe omesse.

Sotto i campi una griglia mostra quante misure valide ha ogni combinazione pezzo × operatore, zero compreso. Lo studio parte solo se il disegno che resta è bilanciato: ogni combinazione con lo stesso numero di misure, almeno 2, e almeno 2 pezzi e 2 operatori. Se non lo è, la griglia colora le combinazioni che rompono il bilanciamento e la riga sopra la griglia dice quale, con le sue righe del foglio. Per esempio in `sbilanciato.csv` P3 / O2 ha una misura sola e le altre due: la finestra lo dice prima di calcolare e non stima nulla. Escludere la stessa replica in tutte le combinazioni lascia il disegno bilanciato con una ripetizione in meno; escluderla in una sola combinazione lo rende non stimabile.

## Modello

Pagina **Modello**:

| Campo | Significato |
|---|---|
| Modello | **Con interazione pezzo × operatore** (predefinito) oppure **Additivo (senza interazione)**. Nel modello additivo somme dei quadrati e gradi di libertà dell’interazione si sommano all’errore, che diventa «Ripetibilità (errore raggruppato)», e pezzo e operatore sono provati contro di essa. |
| Moltiplicatore della variazione di studio k | La variazione di studio è k × DS. Predefinito 6; 5,15 nella pratica meno recente. Accetta la virgola decimale. |
| Limite di specifica inferiore, superiore | Facoltativi, ma vanno inseriti entrambi o nessuno, con il superiore maggiore dell’inferiore. Servono solo per la colonna % tolleranza. |

Il modello resta quello scelto, qualunque sia il valore p dell’interazione: il Riepilogo riporta quel valore solo come informazione.

## Calcoli

Le somme dei quadrati si calcolano dai totali delle celle, dei pezzi e degli operatori, in aritmetica razionale esatta sui valori memorizzati, con un solo arrotondamento finale. Nessuna matrice di disegno viene costruita, e uno spostamento di tutte le misure (per esempio +10¹²) non cambia le somme dei quadrati.

Con a pezzi, b operatori e n ripetizioni:

- ripetibilità σ²ₑ = MSₑ;
- interazione σ²ₚₒ = (MSₚₒ − MSₑ)/n;
- operatore σ²ₒ = (MSₒ − MSₚₒ)/(a·n), pezzo σ²ₚ = (MSₚ − MSₚₒ)/(b·n); nel modello additivo al posto di MSₚₒ c’è l’errore raggruppato;
- riproducibilità = operatore + interazione; Gage R&R = ripetibilità + riproducibilità; variazione totale = Gage R&R + pezzo.

Una stima negativa viene riportata come zero; il valore grezzo resta nella colonna «Stima grezza» e sopra i risultati compare un avviso che nomina le componenti troncate. Le percentuali sono: quota di varianza 100·σ²/σ²ₜₒₜ, % variazione di studio 100·DS/DSₜₒₜ e % tolleranza 100·k·DS/(LSS − LSI). ndc = ⌊1,41·DSₚ/DS_GRR⌋, almeno 1, calcolato in modo esatto con 141/100. Se il Gage R&R è zero l’ndc non è stimabile e il Riepilogo lo dice; se è zero anche la variazione totale, le percentuali restano vuote.

Non viene applicata alcuna soglia di accettazione (10 %, 30 % o altre): l’interpretazione resta a chi usa lo studio.

## Risultati

- **Disegno**: la griglia dei conteggi pezzi × operatori.
- **Righe omesse**: riga del foglio, identificativo, pezzo, operatore e motivo.
- **ANOVA**: GL, SS, MS, F con il suo denominatore e i suoi GL, p.
- **Componenti della varianza**: per ogni sorgente il tipo (componente o subtotale), la stima grezza, la varianza, la DS, la variazione di studio e le tre percentuali, con una nota sulle stime troncate.
- **Medie**: per ogni combinazione numero di misure, media, range, minimo, massimo e righe del foglio. Il grafico di interazione legge questo foglio.
- **Riepilogo**: modello, conteggi, k, limiti, tolleranza, valori principali del Gage R&R, ndc, valore p dell’interazione e componenti troncate.
- **Impostazioni**: la ricetta.

Tutti i numeri sono mostrati e copiati con tutte le cifre memorizzate.

## Grafici

Il grafico delle **componenti** mostra le barre orizzontali delle componenti e, tratteggiati, i subtotali (Gage R&R, riproducibilità, variazione totale), con il valore completo accanto a ogni barra. La casella **Metrica** sotto il grafico sceglie quota di varianza, % variazione di studio o % tolleranza; la % tolleranza è disattivata quando lo studio non ha limiti di specifica.

Il grafico di **interazione** ha i pezzi sull’asse X e una linea per operatore, con colori e simboli diversi. La casella **Ordine dei pezzi** sceglie l’ordine del foglio o la media del pezzo crescente o decrescente. Fai clic su un punto per selezionare la sua combinazione: un anello la evidenzia e il riquadro sotto indica pezzo, operatore, media, numero di misure e righe. Con un doppio clic, o con **Mostra righe sorgenti**, selezioni le sue righe nel foglio. Le righe vengono ritrovate per identità, quindi anche dopo un riordino del foglio la combinazione apre le sue righe. Nei risultati, un doppio clic su una riga di Medie, su una cella di Disegno o su una riga di Righe omesse fa lo stesso.

Cambiare metrica o ordine ricalcola solo il grafico, dal foglio che legge: l’ANOVA non viene ripetuta. Stile, esportazione (PNG, SVG, PDF, TIFF) e layout funzionano come per gli altri grafici; l’anello di selezione non viene esportato.

Modificare una misura ricalcola lo studio e i due grafici; Annulla e Ripeti fanno lo stesso. Un progetto `.alab` conserva colonne, modello, k e limiti.

Su 50.000 misure (500 pezzi × 10 operatori × 10 ripetizioni, generate da `genera_benchmark.py`) il calcolo richiede circa 0,16 s e circa 13 MiB di memoria Python; nella finestra lo studio con i due grafici richiede circa 1 s, una modifica con il ricalcolo circa 0,4 s.

## Non incluso

Disegni annidati o sbilanciati (REML), il metodo delle medie e dei range, intervalli di confidenza delle componenti, studi di tipo 1, bias e linearità, studi per attributi.

## Riferimenti

Automotive Industry Action Group, *Measurement Systems Analysis Reference Manual*, 4ª ed., 2010. Montgomery D. C., Runger G. C., «Gauge capability and designed experiments. Part II», *Quality Engineering* 6(2), 1993. Burdick R. K., Borror C. M., Montgomery D. C., *Design and Analysis of Gauge R&R Studies*, SIAM/ASA 2005.
