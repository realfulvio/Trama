# Capacità di processo

Scegli **Analisi → Sintesi e qualità dei dati → Capacità di processo…** (nella finestra delle analisi è sotto **Esplorazione e sintesi dei dati**, dopo lo studio del sistema di misura) per confrontare una misura con i suoi limiti di specifica. L’analisi riporta la dispersione osservata entro e tra i sottogruppi, gli indici di capacità Cp, Cpk, Cpl, Cpu (DS entro i sottogruppi) e Pp, Ppk, Ppl, Ppu (DS complessiva), e quante misure cadono davvero fuori dai limiti.

L’analisi scrive sette fogli (Riepilogo, Indici, Sottogruppi, Righe scartate, Fuori specifica, Dati dell’istogramma, Impostazioni) e, se non lo togli, aggiunge un istogramma collegato con i limiti e due curve normali. Il foglio di lavoro viene solo letto.

I limiti di specifica vengono dal requisito (disegno, contratto, norma), non dai dati. Non sono limiti di controllo: per sapere se il processo è stabile usa prima le [carte di controllo](control-charts.it.md).

## Un esempio

`docs/examples/Capacita-di-processo.alab` contiene il foglio `lotti` qui sotto (sorgente `tests/data/process_capability/dati/`) con due analisi e i loro istogrammi.

Il foglio ha 12 righe in cinque lotti. L51 non ha la misura e L61 non ha il lotto: vengono scartate entrambe ed elencate. Con **Misura** = `Misura`, **Sottogruppo** = `Lotto`, **Identificativo di riga** = `ID`, LSL = 8 e USL = 14:

| | Valore |
|---|---|
| Misure valide N | 10 |
| Sottogruppi k | 4 (uno, il lotto 4, ha una sola misura) |
| Media | 11 |
| DS entro i sottogruppi (N − k = 6 gdl) | 1.9472202409246537 |
| DS complessiva (N − 1 = 9 gdl) | 2.6666666666666665 |
| Cp = Cpk | 0.5135525910130956 |
| Pp = Ppk | 0.375 |
| Sotto LSL / sopra USL | 1 (L41 = 7) / 1 (L34 = 16) |

Con il solo USL = 10 la media è oltre il limite: Cpu = −0.17118419700436519 e Ppu = −0.125, lasciati negativi; Cpk e Ppk sono gli indici unilaterali del lato superiore, mentre Cp, Pp, Cpl e Ppl non sono definiti.

Gli stessi numeri, e quelli degli altri casi del pacchetto (valori tutti ripetuti dentro ogni lotto, lotti di una sola misura, L34 portata da 16 a 13), sono in `tests/data/process_capability/atteso.json`; `oracolo.py` li ricalcola dai CSV, `verifica.py` confronta con essi un JSON estratto e `controllo.R` controlla la DS entro i sottogruppi con `lm(Misura ~ factor(Lotto))` di R.

## Dati

Pagina **Dati**:

| Campo | Significato |
|---|---|
| Misura | La colonna numerica. |
| Sottogruppo | La colonna che dice a quale sottogruppo appartiene ogni riga (un lotto, un turno, un giorno). Le righe con lo stesso valore formano un sottogruppo ovunque siano nel foglio: non serve che siano vicine e i sottogruppi possono avere numerosità diverse. I sottogruppi sono elencati nell’ordine della loro prima riga. |
| Identificativo di riga (facoltativo) | Una colonna che dà il nome alle righe in Righe scartate e Fuori specifica. Senza, le righe prendono il loro numero nel foglio. |

Una riga viene scartata, ed elencata con il motivo, quando la misura è vuota, esclusa, di testo o non finita, oppure quando manca il sottogruppo. Servono almeno due misure valide; altrimenti la finestra lo dice prima di eseguire.

Pagina **Specifica**:

| Campo | Significato |
|---|---|
| Limite di specifica inferiore (LSL), Limite di specifica superiore (USL) | Almeno uno, come numero finito; con entrambi, LSL deve essere minore di USL. In italiano si può scrivere la virgola decimale. Il valore scritto viene conservato con tutte le cifre. |
| Unità di misura (facoltativa) | Compare sull’asse dell’istogramma e in Impostazioni; al massimo 40 caratteri su una riga. |
| Aggiungi l’istogramma con i limiti di specifica | Attivo in partenza. |

Se la ricetta viene rifiutata, il campo in errore viene bordato, la finestra passa alla sua pagina e gli dà il fuoco; non viene costruita nessuna tabella.

## Calcolo

- Media: la media delle N misure valide (ogni sottogruppo pesa per la sua numerosità).
- DS entro i sottogruppi: √( ΣΣ (x − x̄ᵢ)² / (N − k) ), la DS combinata dei sottogruppi. Un sottogruppo di una sola misura entra in N e nella media ma non aggiunge gradi di libertà. Quando N − k = 0 (ogni sottogruppo ha una misura) la DS entro non è stimabile e la famiglia Cp resta vuota.
- DS complessiva: la DS campionaria delle N misure, con N − 1 gradi di libertà.
- Nessuna correzione c4 o d2.
- Indici: Cpl = (media − LSL)/(3 s), Cpu = (USL − media)/(3 s), Cp = (USL − LSL)/(6 s), Cpk = min(Cpl, Cpu), con s la DS entro i sottogruppi; Pp, Ppk, Ppl e Ppu allo stesso modo con la DS complessiva. I valori negativi restano tali.
- Con un solo limite si calcola l’indice di quel lato, e Cpk (Ppk) è quell’indice unilaterale, scritto esplicitamente nella colonna Nota; Cp, Pp e l’altro lato non sono definiti.
- Una DS pari a zero viene mostrata come 0, e gli indici che dividerebbero per essa sono indicati come non stimabili, con una nota.

Le somme si calcolano in aritmetica razionale esatta sui valori memorizzati, con un solo arrotondamento finale: aggiungere a tutte le misure una costante (anche 10¹²) lascia invariate le DS e gli indici.

I conteggi sotto LSL e sopra USL sono stretti: una misura esattamente sul limite è conforme. Quote e PPM osservati sono i conteggi divisi per N. Dalle curve normali non si estrapola nulla: l’analisi non stima un tasso di difetti atteso e non dà verdetti. Gli indici descrivono i dati; leggerli come proprietà del processo presuppone che il processo sia stabile e che il modello normale sia adeguato.

## Risultati e istogramma

- **Riepilogo**: N, k, sottogruppi di una sola misura, righe scartate, media, le due DS con i gradi di libertà, i limiti, conteggi, quote e PPM osservati.
- **Indici**: gli otto indici con dispersione, lato, valore, DS usata, formula e nota.
- **Sottogruppi**: n, media, DS, somma dei quadrati entro e gradi di libertà di ogni sottogruppo.
- **Righe scartate**: riga del foglio, identificativo, sottogruppo e motivo.
- **Fuori specifica**: ogni misura sotto LSL o sopra USL, il limite e di quanto lo supera.
- **Dati dell’istogramma**: le classi che l’istogramma legge.
- **Impostazioni**: la ricetta, le formule usate e il riferimento.

Tutti i numeri sono mostrati e copiati con tutte le cifre memorizzate. Un doppio clic su una riga di Righe scartate o Fuori specifica, oppure **Mostra righe sorgenti**, seleziona la sua riga nel foglio; la riga viene ritrovata per identità, quindi funziona anche dopo un riordino del foglio.

L’istogramma mostra la densità delle misure, i limiti come linee tratto-punto con le etichette LSL e USL, la media come linea punteggiata, la curva normale con la DS entro i sottogruppi come linea continua e quella con la DS complessiva come linea tratteggiata: le due curve si distinguono per il tratto, non solo per il colore. Una curva con DS nulla o non stimabile non viene disegnata. Un limite molto lontano dai dati è indicato da una freccia sul bordo dell’asse, con il valore nella legenda. La legenda sta sotto il grafico e conserva tutte le cifre. L’istogramma è un grafico normale: stile, esportazione (PNG, SVG, PDF, TIFF) e layout funzionano come per gli altri grafici e non ricalcolano l’analisi.

## Modifiche e ricalcolo

Modificare, escludere o riordinare righe ricalcola l’analisi una volta; un solo Annulla riporta esattamente i risultati precedenti e Ripeti rifà la modifica. Cambiare solo i limiti, l’unità o l’opzione dell’istogramma (Cambia parametri…) riusa le statistiche già calcolate per le stesse misure e gli stessi sottogruppi, quindi non ripassa i dati. In Trama, Modifica → Annulla riguarda le modifiche al foglio; una modifica della ricetta si riporta indietro riaprendo Cambia parametri… (il pulsante Annulla del dialogo lascia ricetta e risultati come erano). Un progetto `.alab` conserva la ricetta.

Sul campione di carico del pacchetto (50.000 misure in 7.001 sottogruppi non contigui) il calcolo richiede circa 0,1 s e l’istogramma circa 0,15 s; nella finestra il primo risultato con l’istogramma compare in meno di un secondo (container Linux, 4 CPU; `tests/bench_process_capability.py`).

## Non incluso

Tassi di difetti o PPM attesi dalle curve normali, intervalli di confidenza degli indici, Cpm e valori obiettivo, capacità per dati non normali (trasformazioni, metodi a percentili), controlli di stabilità (si usano le carte di controllo) e un giudizio di conformità.

## Riferimenti

NIST/SEMATECH e-Handbook of Statistical Methods, §6.1.6 (process capability). Montgomery D. C., *Introduction to Statistical Quality Control*, 8ª ed., Wiley 2019, cap. 8. ISO 22514-2:2017, *Statistical methods in process management — Capability and performance — Part 2*.
