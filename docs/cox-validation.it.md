# Validazione esterna di un modello di Cox

Un modello di Cox sembra sempre migliore sui dati con cui è stato stimato che su pazienti nuovi. La scheda **Validazione** di **Analisi di sopravvivenza → Regressione di Cox** misura come va il modello stimato su una seconda coorte, tenuta in un altro foglio dello stesso progetto: discriminazione (C di Harrell e di Uno), accuratezza complessiva (il Brier nel tempo) e calibrazione a un orizzonte.

Il modello non viene mai ristimato sulla seconda coorte. Coefficienti, livelli di riferimento e rischio di base restano quelli del foglio di stima: le righe di verifica vengono solo valutate.

## Campo d'uso

Tempo singolo, censura a destra, nessuno strato, legami Breslow o Efron. Con il formato a intervalli (inizio, fine], con gli strati o con i legami esatti condizionali la scheda rifiuta la ricetta prima di qualsiasi calcolo e dice quale impostazione spegnere.

## La scheda Validazione

| Campo | Significato |
|---|---|
| Validazione esterna | Spenta in tutte le ricette esistenti. Una ricetta che non l'ha mai accesa non riceve nessuna delle sue chiavi. |
| Foglio di verifica | Un altro foglio dati del progetto. Il foglio di stima stesso viene rifiutato. |
| Associazioni | Una riga per Tempo, una per Evento e una per ogni predittore del modello, ciascuna con una colonna del foglio di verifica. Le colonne con lo stesso nome vengono proposte, le altre si scelgono a mano. Un ruolo senza colonna, una colonna che il foglio non ha più o una colonna usata due volte viene segnalata nella colonna **Controllo** e blocca OK. |
| Valore evento / censura di verifica | I codici del foglio di verifica, copiati da quelli di stima quando la scheda si apre la prima volta. Possono essere diversi da quelli di stima. |
| Stessa unità dei tempi confermata | Va spuntata. Trama non può distinguere giorni da mesi: questa casella serve a ricordarlo. |
| Orizzonti del Brier | Fino a 50 tempi positivi distinti, separati da punto e virgola (`1; 2,5; 4` oppure `1; 2.5; 4`). |
| Orizzonte τ di Uno | Nella C di Uno entrano solo gli eventi entro τ. |
| Orizzonte e gruppi di calibrazione | L'orizzonte della tabella e del grafico di calibrazione, e da 1 a 10 gruppi (10 di base). |
| Livello di confidenza | Per l'intervallo di Kaplan–Meier di ogni gruppo di calibrazione e per il bootstrap (95% di base). |
| Bootstrap, repliche, seme | Spento di base; da 100 a 100 000 repliche, seme da 0 a 2³² − 1. |
| Grafico di calibrazione / del Brier collegato | Proposti quando si accende la validazione; ogni grafico viene aggiunto una volta sola. |

Una riga di verifica che non si può valutare resta in **Previsioni** con il motivo: cella mancante o esclusa, testo al posto di un numero, tempo negativo, stato che non è nessuno dei due codici, oppure una categoria di un predittore categorico che i dati di stima non avevano. Una colonna senza nessun numero, o una colonna di stato in cui non compare nessuno dei due codici, ferma l'analisi con un messaggio sulle associazioni.

## Che cosa si calcola

Per un soggetto di verifica con riga di predittori x, il predittore lineare è η = x·β e la sopravvivenza prevista è S(t) = exp(−H₀(t)·e^η), con H₀ il rischio cumulativo di base di Breslow del modello di stima (anche dopo una stima con Efron). Un η più alto vuol dire rischio più alto; due rischi sono pari solo quando sono esattamente uguali.

**G** è la curva di Kaplan–Meier della censura sulle righe di stima usate dal modello. A un tempo con eventi e censure, gli eventi escono per primi dall'insieme a rischio. G è nota solo fino all'ultimo tempo di stima: un orizzonte successivo non viene estrapolato, e previsioni e punteggi restano vuoti con il motivo *Oltre il follow-up di stima*.

* **C di Harrell.** Per ogni soggetto i con evento, i partner sono i soggetti osservati dopo, più quelli censurati allo stesso tempo. Due eventi allo stesso tempo non formano una coppia. Una coppia è concordante quando il soggetto con l'evento ha il rischio più alto; rischi uguali valgono mezzo.
* **C di Uno a τ.** Le stesse coppie, solo per eventi con T ≤ τ, ciascuna pesata 1/G(T−)².
* **Brier a t.** La media su tutti gli N soggetti di verifica di S(t)²/G(T−) per un evento entro t (un evento proprio a t conta), (1 − S(t))²/G(t) per un soggetto ancora a rischio dopo t e 0 per un soggetto censurato entro t. Quando G(t) vale 0, o G(T−) vale 0 per un evento, l'orizzonte resta senza punteggio e dice perché.
* **Brier integrato.** La media trapezoidale tra il primo e l'ultimo orizzonte valido. Un orizzonte senza punteggio in mezzo la interrompe; con meno di due orizzonti validi non c'è.
* **Calibrazione.** I soggetti vengono ordinati per rischio previsto 1 − S(t) (poi per riga di origine) e divisi in gruppi il più possibile uguali; rischi uguali stanno sempre nello stesso gruppo. Ogni gruppo mostra il rischio previsto medio e il rischio osservato, 1 − Kaplan–Meier a t, con l'intervallo log-log usato nelle altre curve di sopravvivenza di Trama. Un gruppo il cui ultimo tempo è prima dell'orizzonte non ha rischio osservato.

La concordanza si conta senza passare tutte le coppie: i soggetti si ordinano una volta per tempo e rischio, e ogni pesatura costa qualche somma cumulativa, quindi 50 000 soggetti richiedono molto meno di un secondo.

## Bootstrap

Ogni replica estrae N soggetti di verifica con reinserimento; modello e G restano fissi, quindi l'intervallo riflette solo il campionamento della coorte di verifica. Le copie di uno stesso soggetto non fanno mai coppia tra loro. I limiti percentili compaiono quando almeno il 90% delle repliche richieste dà un valore, altrimenti **Intervallo** dice quante erano valide. Lo stesso seme dà gli stessi limiti. Il carico repliche × soggetti si controlla prima di estrarre qualsiasi campione (limite 200 milioni). Il bootstrap gira in background con la barra di avanzamento; **Annulla** lascia il progetto com'era.

## Risultati

Prima i soliti fogli del Cox, poi:

* **Validazione**: C di Harrell, C di Uno e Brier integrato con stima, intervallo, repliche valide e scartate, esito, limite di tempo, soggetti, eventi, coppie confrontabili, concordanti, discordanti e a rischio pari, tempi d'evento pari e somma dei pesi.
* **Brier**: una riga per orizzonte con N, eventi entro t, censurati entro t, a rischio dopo t, G(t), punteggio, intervallo ed esito.
* **Calibrazione**: una riga per gruppo con N, intervallo di rischio, rischio previsto medio, eventi entro t, rischio osservato e il suo intervallo.
* **Previsioni**: ogni riga del foglio di verifica con riga di origine, predittore lineare, gruppo di calibrazione, esito (usata, oppure il motivo) e S(t) a ogni orizzonte.
* **Impostazioni della verifica**: la ricetta e le regole qui sopra, a parole.

Ogni numero conserva le cifre del calcolo; copia ed esportazione le scrivono tutte.

Il **grafico di calibrazione** mette il rischio previsto medio contro quello osservato, con gli intervalli e la diagonale della calibrazione perfetta. Il **grafico del Brier** unisce i punteggi in ordine di tempo e interrompe la linea dove un orizzonte non ha punteggio. Entrambi leggono solo il loro foglio: stile, esportazione e riapertura non ristimano e non rifanno la verifica.

## Ricalcolo

Il modello stimato resta in memoria finché non cambiano i dati di stima o un'impostazione del modello. Modificare il foglio di verifica, o un campo della scheda Validazione, ricalcola le misure con lo stesso modello; modificare il foglio di stima lo ristima. Rinominare il foglio di verifica aggiorna la ricetta. Un progetto salvato conserva la ricetta, non il modello: riaperto in una nuova sessione, il modello si stima una volta.

## Verifiche

`tests/data/cox_validation/` contiene i dati del pacchetto. `risultato_motore.py` esegue il caso isolato (rischi e sopravvivenze di prova al posto del modello) e scrive `risultato.json`, che `verifica.py` confronta con `atteso.json`: C di Harrell 0,75 su 8 coppie, C di Uno a τ = 4 0,6402877697841727 con somma dei pesi 8,6875, Brier 0,258125 e 0,213, e i due gruppi di calibrazione. `confronto_r.py` stima in Trama le coorti di R (120 + 54 soggetti) e le confronta con R 4.6.2 e survival 3.8.12 (`oracolo.R`): prima le previsioni (predittore lineare entro 1,3·10⁻¹², sopravvivenza entro 2,7·10⁻¹³), poi C di Harrell, C di Uno e Brier (entro 2·10⁻¹⁴).

Dove Trama e lo script R differiscono di proposito: nella C di Uno Trama conta come partner anche un soggetto censurato allo stesso tempo dell'evento (come in Harrell), lo script solo T_j > T_i (le coorti R non hanno pari di questo tipo, quindi i numeri coincidono); G toglie gli eventi prima delle censure allo stesso tempo; nulla viene estrapolato oltre il follow-up di stima; il rischio di base è Breslow anche dopo una stima con Efron, mentre `survfit` su un `coxph` con Efron e tempi pari usa il rischio di base di Efron.

Il progetto di esempio `docs/examples/Validazione-esterna-Cox.alab` si apre con le due coorti, l'analisi e i due grafici collegati.

## Non incluso

Strati, dati a intervalli (inizio, fine], rischi competitivi, ricalibrazione del modello, curve di decisione e curve ROC dipendenti dal tempo della coorte di verifica (per un punteggio già presente in un foglio c'è la [ROC dipendente dal tempo](time-dependent-roc.it.md)).
