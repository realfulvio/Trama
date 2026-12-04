# Correlazione canonica

**Analizza → Correlazione canonica…** (inglese: Analyze → Canonical correlation…; nell'elenco del dialogo di analisi sta sotto *Esplorazione e sintesi dei dati*, subito dopo la correlazione parziale) misura quanto sono legati due **insiemi** di variabili numeriche misurate sulle stesse righe, per esempio tre misure di laboratorio (X) e due punteggi clinici (Y). Cerca la combinazione lineare delle X e quella delle Y che hanno la correlazione più alta, poi una seconda coppia non correlata con la prima, e così via.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Correlazione-canonica.alab`.

## Il calcolo

Con *p* variabili X e *q* variabili Y, sulle *n* righe usate:

1. ogni colonna è standardizzata con la sua media e la deviazione standard campionaria (divisore *n* − 1);
2. ciascun blocco standardizzato è scomposto con una QR sottile, e la SVD del prodotto delle due basi dà le **correlazioni canoniche** r₁ ≥ r₂ ≥ … ≥ 0;
3. le coppie sono *min(p, q)*; i **pesi standardizzati** danno punteggi canonici U e V con media 0 e varianza 1 sulle righe usate.

**Segno.** Una coppia è definita a meno del segno. Trama sceglie positivo il peso X più grande in valore assoluto (a parità, quello della colonna che viene prima nell'elenco X); i pesi Y seguono, in modo che la correlazione tra U e V sia positiva.

**Radici uguali.** Se due correlazioni canoniche coincidono (entro 1e-9), i pesi di quelle coppie identificano solo il piano che generano: qualunque loro rotazione è ugualmente valida. Trama lo scrive nelle note e indica le coppie.

**Lambda di Wilks.** Per la coppia *k* è il prodotto di 1 − r² dalla coppia *k* all'ultima. Trama non calcola test né valori p.

**Rifiuti.** Prima del calcolo sono rifiutati, con il campo e la pagina del dialogo giusti:

- una colonna costante nelle righe usate;
- un blocco a **rango incompleto** (una colonna combinazione lineare delle altre dello stesso blocco), con il nome della colonna e delle altre;
- righe usate non più di *p* + *q* (con 3 X e 2 Y ne servono almeno 6);
- una colonna presente sia in X sia in Y;
- meno di 2 o più di 50 variabili in un blocco.

## Il dialogo

Tre pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni elenco e casella. Il dialogo sta in 1024×768.

1. **Dati.** *Variabili X* e *Variabili Y*: si spuntano le colonne numeriche e si mettono in ordine con *Su* e *Giù*; l'ordine è quello delle tabelle. Spuntare una colonna in un insieme la toglie dall'altro. Sotto, i ruoli scelti, il numero di coppie canoniche e quante righe complete ci sono rispetto al minimo. Poi *Etichette di riga*, una colonna copiata nella tabella dei punteggi che non entra nel calcolo.
2. **Opzioni.** *Coppie canoniche mostrate* (*Tutte* oppure da 1 a *min(p, q)*): limita pesi, carichi, ridondanza e punteggi, non il calcolo, che trova sempre tutte le radici. *Punteggi canonici*, *Mostra grafico* e *Coppia nel grafico*.
3. **Proiezione.** Il foglio da proiettare e, per ogni variabile X e Y, la colonna di quel foglio da cui leggerla (sono proposte le colonne con lo stesso nome); *Etichette di riga della proiezione*. Una colonna associata a due variabili è rifiutata subito, senza avviare il calcolo.

Un errore riporta il dialogo sulla pagina e sul campo giusti.

## Righe usate, escluse e incomplete

Contano solo le colonne X e Y scelte. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, **incompleta** se manca un valore, **usata** altrimenti. Le righe vuote del foglio non sono elencate. Una cella piena che non è un numero (testo in una colonna numerica importata) blocca l'analisi con il nome della variabile, la riga e il valore.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo dei dati** | variabili X e Y, righe usate, incomplete ed escluse, coppie canoniche e coppie mostrate |
| **Correlazioni canoniche** | per ogni coppia: correlazione canonica, r², lambda di Wilks sequenziale |
| **Pesi standardizzati** | blocco, variabile, un valore per coppia: i coefficienti che danno U e V dalle colonne standardizzate |
| **Carichi strutturali** | correlazione di ogni variabile con il punteggio canonico del suo blocco |
| **Carichi incrociati** | correlazione di ogni variabile X con V e di ogni variabile Y con U |
| **Ridondanza** | per coppia: adeguatezza (media dei carichi strutturali al quadrato) e ridondanza (adeguatezza × r²) di X e di Y |
| **Punteggi canonici** | una riga per ogni riga del foglio: riga d'origine, identità, etichetta, stato, U1…, V1…; le righe non usate restano con lo stato e senza punteggi |
| **Punteggi proiettati**, **Mappa della proiezione** | con un foglio da proiettare, vedi sotto |
| **Note** | lambda di Wilks, radici uguali, coppie mostrate, proiezione |

A schermo e nei file ci sono **tutte le cifre** dei risultati.

Il **grafico** collegato mostra V contro U per la coppia scelta: punti per le righe di stima e rombi per le righe proiettate, con r nel titolo.

## Proiettare un altro foglio

I punteggi proiettati usano medie, deviazioni standard e pesi del fit così come sono: il foglio proiettato **non entra nella stima**. **Punteggi proiettati** ha una riga per ogni riga del foglio scelto, nell'ordine del foglio, con lo stato *Proiettata*, *Valore mancante*, *Esclusa* o *Valore non valido* e il motivo (per esempio «Valore mancante in B2 (Y2)»). Una riga è proiettata solo se ogni cella associata contiene un numero. **Mappa della proiezione** riporta variabile, blocco e colonna usata.

Il foglio da proiettare è una dipendenza del risultato: se lo si rinomina la ricetta segue il nuovo nome, e il collegamento resta dopo il salvataggio e la riapertura del progetto.

| Cambia | Effetto |
| --- | --- |
| una cella del foglio da **proiettare** | si rifanno solo i punteggi proiettati: **nessuna nuova stima** |
| una cella, un'esclusione o una riga del foglio di **stima** | il modello è stimato di nuovo **una volta** |
| coppie mostrate, coppia nel grafico, stile o esportazione del grafico | nessuna nuova stima |
| Annulla / Ripeti | tornano i risultati di prima senza rifare stime già fatte |

## Confronto con R

Sui casi del pacchetto (94 righe usate, 3 + 2 variabili, proiezione di 4 righe) correlazioni, r², lambda di Wilks, pesi, carichi e punteggi coincidono con `stats::cancor` di R, riportato alla stessa scala e alla stessa regola del segno, entro 1,4e-15 in assoluto. Su due insiemi sintetici (2.000 righe con 5 + 4 variabili, 50.000 righe con 8 + 8) le correlazioni coincidono entro 3e-15 e i pesi entro 3e-13. Trama non dipende da R.

## Prestazioni

Container Linux, Python 3.13, 50.000 righe con 8 + 8 variabili e un foglio da proiettare di 50.000 righe (`python tests/bench_canonical.py`):

| Passo | Tempo | Stime |
| --- | --- | --- |
| primo calcolo | 0,40 s | 1 |
| una cella del foglio di stima | 0,40 s | 1 |
| solo il foglio da proiettare | 0,40 s | 0 |
| solo la presentazione (coppie mostrate, coppia nel grafico) | 0,37 s | 0 |
| riapertura (cache delle stime vuota) | 0,38 s | 1 |
| esportazione in CSV delle 10 tabelle (34 MiB) | 1,98 s | 0 |

Picco di memoria Python/NumPy del primo calcolo: circa 62 MiB. Il tempo è quasi tutto nella costruzione delle tabelle dei punteggi; la stima vera e propria richiede pochi centesimi di secondo.
