# Studio del sistema di misura (Gage R&R)

Scegli **Analisi → Studio del sistema di misura (Gage R&R)…** (nella finestra delle analisi è sotto **Esplorazione e sintesi dei dati**, subito dopo le carte di controllo) per capire quanta parte della variabilità osservata viene dallo strumento e da chi misura, e quanta dai pezzi. Lo studio predefinito è incrociato: ogni operatore misura ogni pezzo lo stesso numero di volte. Quando ogni operatore misura pezzi propri (prove distruttive, pezzi che non possono passare da una sede all’altra), scegli il disegno annidato: vedi [Disegno annidato](#disegno-annidato).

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

## Disegno annidato

Nella pagina **Dati**, **Disegno** sceglie **Incrociato** (predefinito) o **Annidato**. Nel disegno annidato ogni operatore misura pezzi che nessun altro operatore misura: un pezzo è la coppia (operatore, codice del pezzo). Lo stesso codice sotto due operatori, P-01 di Nora e P-01 di Hugo, sono due pezzi diversi. I codici mantengono il tipo: 1 e "1" sono codici diversi.

I campi sono gli stessi dello studio incrociato (misura, pezzo, operatore, replica e identificativo di riga facoltativi). Il disegno deve essere bilanciato: ogni operatore con lo stesso numero di pezzi b ≥ 2, ogni pezzo con lo stesso numero di misure r ≥ 2, almeno a = 2 operatori. Con la colonna della replica, ogni pezzo ha gli stessi identificativi di replica, tutti distinti. Il primo problema trovato viene indicato con la sua posizione: l’operatore con un numero diverso di pezzi, la coppia (operatore / pezzo) con un numero diverso di misure e le sue righe del foglio, la replica ripetuta dentro un pezzo. In `tests/data/gage_rr_nested/dati/sbilanciato.csv` il messaggio è «Misure valide del pezzo P-03 dell’operatore Hugo: 1; degli altri pezzi: 2 … Righe del foglio di Hugo / P-03: 11» e non viene stimato nulla.

Se un codice di pezzo compare sotto più operatori, la finestra chiede una conferma: spunta **Codici di pezzo locali a ogni operatore** solo se sono davvero pezzi diversi. Se tutti gli operatori hanno misurato gli stessi pezzi, il disegno giusto è quello incrociato. Senza la spunta lo studio non parte e il messaggio elenca i codici condivisi con i loro operatori. La spunta resta nella ricetta; non serve (e non compare) quando ogni codice appartiene a un solo operatore. La griglia sotto i campi elenca ogni coppia con il suo numero di misure e gli altri operatori sotto cui compare lo stesso codice.

La pagina **Modello** ha un solo modello: la casella **Modello** è nascosta e la nota sopra spiega perché. k e i limiti di specifica funzionano come nello studio incrociato.

Con a operatori, b pezzi per operatore e r misure per pezzo, l’ANOVA ha tre righe più il totale:

| Sorgente | GL | Provata contro |
|---|---|---|
| Operatore | a − 1 | Pezzo (operatore) |
| Pezzo (operatore) | a(b − 1) | Ripetibilità |
| Ripetibilità | ab(r − 1) | |
| Totale | abr − 1 | |

F dell’operatore = MS_O / MS_P(O), F del pezzo = MS_P(O) / MSₑ. Quando la media quadratica del denominatore è zero, F e p restano vuoti e la colonna Nota dice «Il quadrato medio del denominatore è nullo». Le somme dei quadrati si calcolano dai totali delle coppie e degli operatori, in modo esatto, come nello studio incrociato.

Le componenti (stime grezze prima del troncamento):

- ripetibilità σ²ₑ = MSₑ;
- pezzo (pezzo-pezzo) σ²ₚ₍ₒ₎ = (MS_P(O) − MSₑ)/r;
- riproducibilità σ²ₒ = (MS_O − MS_P(O))/(b·r);
- Gage R&R = ripetibilità + riproducibilità; variazione totale = Gage R&R + pezzo.

Non c’è interazione: nessun pezzo è misurato da due operatori. Troncamento a zero, percentuali, % tolleranza e ndc seguono esattamente lo studio incrociato.

`docs/examples/Gage-RR-annidato.alab` contiene i tre fogli consegnati: `annidato` (Nora e Hugo, 3 pezzi ciascuno, 2 misure, codici P-01…P-03 sotto entrambi gli operatori, confermati come locali), `operatore-zero` (le medie degli operatori coincidono) e `sbilanciato` (rifiutato). I due studi usano k = 6 e limiti 70 e 150. Per `annidato`:

| Sorgente | GL | SS | MS | F | p |
|---|---|---|---|---|---|
| Operatore | 1 | 1200 | 1200 | 37.5 | 0.0036022326091040033 |
| Pezzo (operatore) | 4 | 128 | 32 | 16 | 0.002357017909204498 |
| Ripetibilità | 6 | 12 | 2 | | |
| Totale | 11 | 1340 | | | |

Ripetibilità 2, pezzo (32 − 2)/2 = 15, riproducibilità (1200 − 32)/6 = 194.66666666666666. Gage R&R = 196.66666666666666 (DS 14.023789311975086) su 211.66666666666666: il 92.91338582677166 % della varianza, il 96.39158979224881 % della variazione di studio, il 105.17841983981315 % della tolleranza; ndc = 1. In `operatore-zero` MS_O = 0, la riproducibilità grezza vale (0 − 32)/6 = −5.333333333333333 ed è riportata come zero, con l’avviso sopra i risultati. Quando tutte le misure sono uguali, tutti i test F restano vuoti, le percentuali di varianza e di variazione di studio restano vuote e l’ndc non è stimabile.

`tests/data/gage_rr_nested/` contiene i casi consegnati, `oracolo.R` (R, `aov` con `Error`), `atteso.json` e `verifica.py`; `tests/gage_rr_nested_adapter.py` scrive il JSON che `verifica.py` controlla.

I risultati hanno gli stessi sette fogli dello studio incrociato, con queste differenze:

- **Disegno**: una riga per operatore: pezzi, misure per pezzo, misure, codici presenti anche sotto altri operatori.
- **Medie**: una riga per pezzo (operatore, pezzo) con misure, media, range, minimo, massimo e righe del foglio.
- **Riepilogo**: disegno, operatori, pezzi per operatore, pezzi, misure per pezzo, la conferma dei codici di pezzo, la colonna della misura (i valori sono nelle unità originali del foglio) e la risoluzione della misura, cioè il passo più piccolo tra due valori memorizzati distinti, calcolato in modo esatto. Poi k, limiti, valori del Gage R&R e ndc, come nello studio incrociato.

Il secondo grafico collegato è **Misure per pezzo entro operatore** al posto del grafico di interazione: un blocco per operatore, separato da una linea verticale e con il nome in alto; dentro ogni blocco i pezzi di quell’operatore, ciascuno con la linea minimo–massimo e la media, e una linea tratteggiata per la media dell’operatore. Colori e simboli cambiano per operatore. **Ordine dei pezzi** ordina i pezzi dentro ogni operatore. Fai clic su un pezzo per selezionarlo; con un doppio clic, o con **Mostra righe sorgenti**, selezioni le sue righe del foglio. Nei risultati, un doppio clic su una riga di Medie seleziona le righe di quel pezzo, su una riga di Disegno le righe di tutti i pezzi di quell’operatore.

I progetti salvati prima di questa versione si aprono con il disegno incrociato e con gli stessi risultati e grafici; uno studio incrociato salva ancora la stessa ricetta di prima.

Su 50.000 misure (10 operatori × 500 pezzi ciascuno × 10 misure, `tests/bench_gage_rr_nested.py`) il controllo della finestra richiede circa 0,03 s e lo studio circa 0,19 s, con circa 15 MiB di memoria Python; nella finestra lo studio con i due grafici richiede circa 0,65 s, una modifica con il ricalcolo circa 0,45 s.

## Non incluso

Disegni sbilanciati (REML), annidati o incrociati, il metodo delle medie e dei range, intervalli di confidenza delle componenti, studi di tipo 1, bias e linearità, studi per attributi.

## Riferimenti

Automotive Industry Action Group, *Measurement Systems Analysis Reference Manual*, 4ª ed., 2010. Montgomery D. C., Runger G. C., «Gauge capability and designed experiments. Part II», *Quality Engineering* 6(2), 1993. Burdick R. K., Borror C. M., Montgomery D. C., *Design and Analysis of Gauge R&R Studies*, SIAM/ASA 2005.
