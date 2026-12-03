# Regressione hurdle per conteggi

**Analizza → Regressione hurdle per conteggi…** (inglese: Analyze → Hurdle count regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, subito dopo la binomiale negativa) stima un modello a due parti per **conteggi con molti zeri**: una parte decide se il conteggio è zero o positivo, l'altra quanto vale quando è positivo. Serve quando gli zeri sono troppi (o troppo pochi) per una Poisson o una NB2 ordinaria e quando i fattori che portano a «almeno un evento» non sono gli stessi che ne determinano il numero.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato è un'analisi come le altre: si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Regressione-hurdle.alab`. Guida in inglese: [hurdle-count.en.md](hurdle-count.en.md).

## Il modello

Per ogni riga usata, con π = P(Y > 0) e il modello di conteggio *base* di media μ:

    logit π = Zγ                       (probabilità di un positivo, su tutte le righe usate)
    log μ   = Xβ + log E               (conteggio, stimato solo sulle righe positive)
    P(Y = 0) = 1 − π
    P(Y = k) = π · P_base(k) / (1 − P_base(0))      per k ≥ 1

- La **probabilità di un positivo** è una logistica binaria su `Y > 0`.
- Il **conteggio se positivo** è una **Poisson troncata a zero** oppure una **binomiale negativa NB2 troncata a zero**, con Var_base(Y) = μ + αμ² e α > 0 stimata. La log-verosimiglianza di una riga positiva è `log P_base(y) − log(1 − P_base(0))`; massa a zero e termine di troncamento sono calcolati in scala logaritmica, quindi medie molto piccole o molto grandi non perdono cifre.
- L'**esposizione** E è facoltativa: se la scegli, `log E` entra nella sola parte conteggio con coefficiente 1 (offset). Deve essere un numero strettamente positivo.
- Le due parti non hanno parametri in comune: si stimano separatamente e le log-verosimiglianze si sommano. È il modello hurdle binomiale-logit di `pscl::hurdle(..., zero.dist = "binomial")` con l'offset nella sola formula del conteggio. **Non** è un hurdle con la parte binaria derivata da una distribuzione di conteggi.

Le due parti hanno ciascuna i propri predittori numerici e categorici, i livelli di riferimento e la possibilità di usare la sola intercetta. Le colonne di testo sono sempre categoriche; il livello di riferimento predefinito è il primo nell'ordine del foglio. Fino a 32 coefficienti per parte compresa l'intercetta, fino a 500.000 righe.

### Stima

Entrambe le parti lavorano su predittori continui centrati e scalati (le variabili indicatrici restano 0/1); stime e covarianze sono riportate nella parametrizzazione del foglio.

- **Logit**: Newton–Raphson con dimezzamento del passo. La **separazione** completa o quasi completa (un termine che predice da solo quali conteggi sono positivi) ferma l'analisi e nomina il termine.
- **Poisson troncata**: Newton–Raphson con Hessiana analitica.
- **NB2 troncata**: massimizza in (β, log α) con score analitico e curvatura da differenze centrali dello score; alla soluzione controlla score e curvatura. Se il massimo sta al **limite Poisson** (α → 0) l'analisi si ferma con uno stato riconoscibile e propone di ripetere con la Poisson troncata; se α cresce senza limite (oltre 1e6), la curvatura è singolare o non c'è convergenza, si ferma con il motivo. Un fit che «è solo tornato» non viene mai mostrato come riuscito.

Il calcolo si può **annullare**: resta l'ultimo risultato completo.

### Inferenza

Wald: errori standard dall'inversa dell'informazione osservata di ciascuna parte, intervalli stima ± z·ES, test z e valore p. Le trasformazioni esponenziali sono etichettate per quello che sono:

- **Odds ratio** (probabilità di un positivo): odds di un conteggio positivo;
- **Rapporto dei tassi** (conteggio): rapporto delle medie del modello *base* non troncato. Il rapporto delle medie condizionate E(Y | Y > 0) dipende anche dalla correzione per il troncamento, quindi non coincide.

Per NB2 la dispersione ha una riga propria nella tabella **Dispersione**: stima, ES e intervallo sono sulla scala **log(α)** (lo dice la colonna *Scala dell'ES*), α e i suoi limiti sono gli esponenziali, θ = 1/α è il parametro di forma di `pscl`.

AIC e BIC usano tutti i coefficienti delle due parti, più α se stimata; il BIC usa la N dell'insieme comune.

### Confronto con R (pscl)

Sui dati sintetici del pacchetto (`tests/data/hurdle_count/`) stime, log-verosimiglianze, AIC, BIC, α e masse previste coincidono con il riferimento di R entro le tolleranze di `tolleranze.json` (verificatore `verifica.py`: PASS su 6 casi), e gli **errori standard** coincidono con `pscl::hurdle` 1.5.9 entro circa 1e-8 (`oracolo-se.R` scrive `pscl-se.tsv`, letto dai test). Trama non ha nessuna dipendenza da R.

## Il dialogo

Cinque pagine; **Invio** esegue, **Esc** annulla, **Tab** attraversa ogni tabella e ogni casella (nelle tabelle le frecce cambiano riga e la barra spaziatrice spunta). Il dialogo sta in 1024×768.

1. **Dati.** *Conteggio*, *Esposizione* (facoltativa), *Livelli di riferimento* (uno per ogni predittore categorico di una delle due parti), *Livello di confidenza (%)*.
2. **Positivo o zero.** La tabella dei predittori della probabilità di un positivo (*Predittori* e *Categorico*) e *Solo intercetta*.
3. **Conteggio se positivo.** La tabella dei predittori del conteggio, *Solo intercetta* e la *Distribuzione del conteggio* (Poisson o NB2 troncata a zero).
4. **Previsioni.** Il foglio a cui applicare il modello, per ogni variabile la colonna di quel foglio da cui leggerla (proposta per nome, anche dopo un prefisso: `s_z` per `Z`; si può correggere) e una colonna facoltativa di etichette delle righe.
5. **Grafico.** *Mostra il grafico*, la riga del foglio delle previsioni e K, il conteggio massimo mostrato (da 1 a 50).

Il conteggio e l'esposizione non possono stare fra i predittori. Un errore riporta il dialogo sulla pagina e sul campo giusti, con il messaggio sotto il titolo.

## Righe usate, escluse e incomplete

Contano solo le colonne scelte (conteggio, esposizione, predittori delle due parti). Una riga è:

- **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*;
- **incompleta** se una di quelle celle è vuota;
- **usata** altrimenti.

Le righe mancanti o escluse escono **una volta sola** dall'insieme comune, che vale per entrambe le parti. Una cella piena ma inutilizzabile ferma l'analisi con la **riga d'origine** (da 1) e il motivo: conteggio frazionario, negativo o non numerico, esposizione non positiva o non numerica, testo in un predittore numerico.

Casi rifiutati, sempre con un messaggio sul campo giusto e senza un risultato che sembri riuscito:

- nessun positivo (tutti zeri) o nessuno zero;
- separazione nella probabilità di un positivo;
- disegno a rango insufficiente in una delle due parti (con il nome del termine), termine costante, meno righe che coefficienti;
- un livello di un predittore categorico assente fra i positivi (il termine è costante nella parte conteggio);
- **positivi tutti uguali a 1**: la parte troncata ha il massimo al confine μ → 0 e nessuna stima finita;
- NB2 al limite Poisson, α illimitata, curvatura singolare, mancata convergenza.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo del modello** | conteggio, esposizione, distribuzione, N, N positivi, N zeri, righe escluse e incomplete, parametri, α, log-verosimiglianza della probabilità di un positivo, del conteggio e congiunta, AIC, BIC, metodo di covarianza, livello di confidenza, iterazioni e max \|score\| di ciascuna parte |
| **Coefficienti della probabilità di un positivo** | Termine, Stima, ES, IC inferiore e superiore, z, p, Odds ratio con limiti |
| **Coefficienti del conteggio** | Termine, Stima, ES, IC, z, p, Rapporto dei tassi con limiti |
| **Dispersione** | solo NB2: log(α) con ES e IC, α con limiti, θ, scala dell'ES |
| **Calibrazione** | zeri osservati e attesi, totale dei conteggi osservato e atteso sul campione, con la differenza (descrittiva, non è un test) |
| **Valori stimati** | per ogni riga del foglio di stima: riga d'origine, osservato, P(Y > 0), media condizionata, media, P(Y = 0), stato e motivo |
| **Predittori** | parte, tipo, livello di riferimento, livelli e termini |
| **Note** | il modello, il significato degli esponenziali, la covarianza, la scala della dispersione, l'offset |
| **Associazione delle colonne**, **Previsioni sul foglio**, **Masse del grafico** | con un foglio di previsioni e il grafico, vedi sotto |

A schermo e nei file ci sono **tutte le cifre**.

## Applicare il modello a un altro foglio

La tabella **Previsioni sul foglio** ha una riga per ogni riga del foglio, nell'ordine del foglio, con riga d'origine ed etichetta. Per le righe valide:

- P(Y > 0) = π;
- **media condizionata** μ / (1 − P_base(0));
- **media** = π × media condizionata;
- P(Y = 0) = 1 − π e P(Y = k) = π · P_base(k) / (1 − P_base(0)) per k da 1 a K;
- **P(Y > K)** dalla coda numerica del modello base, non come 1 meno una somma già arrotondata.

Una riga con un predittore mancante, un livello che non era nei dati di stima, un valore non valido o un'esposizione mancante o non positiva resta **vuota** con lo stato e il motivo (che nomina colonna e valore).

Le codifiche dei fattori e le colonne del modello sono salvate con il modello stimato, quindi le previsioni si ricostruiscono identiche anche dopo aver riaperto il progetto.

## Il grafico

**Masse previste** per una riga del foglio delle previsioni: una barra per ogni k da 0 a K e una barra distinta **> K** con la coda. Se la riga scelta non è più nel foglio o non ha una previsione valida, il grafico e la tabella *Masse del grafico* lo dicono invece di mostrare barre. Il grafico è collegato: si aggiorna con l'analisi.

## Una sola stima per revisione dei dati

Ogni parte è conservata con un'impronta del suo disegno, degli esiti e degli offset (e della distribuzione per il conteggio). Cambiare **solo** il foglio delle previsioni, la riga del grafico, K o l'aspetto del grafico non ristima nulla; passare da Poisson a NB2 ristima solo la parte conteggio. Modificare il foglio di stima ristima solo la parte che cambia.

## Prestazioni

`python tests/bench_hurdle.py` (50.000 righe, 6 predittori fra le due parti, esposizione) misura stima, previsione su un secondo foglio di 50.000 righe, memoria di picco e latenza di Annulla. Nel container di sviluppo Linux: stima NB2 circa 1,2 s, previsioni e grafico circa 1,5 s (con il tracciamento della memoria attivo), picco circa 40 MiB, Annulla in pochi millisecondi.
