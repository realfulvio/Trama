# Regressione logistica binaria ridge

**Analizza → Regressione logistica binaria ridge…** (inglese: Analyze → Binary ridge logistic regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, subito dopo la regressione ridge) stima la probabilità di un esito su due da uno o più predittori numerici, anche quando i predittori sono **collineari** o gli esiti sono **separati**, casi in cui la logistica ordinaria non converge o dà coefficienti infiniti. Una penalità λ sulla somma dei quadrati dei coefficienti tiene la stima finita; λ si fissa a mano oppure si sceglie con la validazione incrociata. Il modello può dare la probabilità anche per le righe di un **secondo foglio** del progetto.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Logistica-ridge.alab`.

## Il modello

L'esito scelto come *Esito evento* vale y = 1, l'altro y = 0. Con i predittori sulla scala scelta, z = (x − media) / scala, e il predittore lineare η = β₀ + z β, i coefficienti minimizzano

    Σ [ log(1 + e^η) − y η ] + λ/2 Σ βⱼ²

cioè la somma delle log-loss delle righe più la penalità. L'**intercetta β₀ c'è sempre e non è penalizzata**. P(evento) = 1 / (1 + e^−η).

- **Risposta** con esattamente **due esiti** (testo, numeri o vero/falso) e da **1 a 32 predittori** numerici distinti, nell'ordine in cui li spunti (è l'ordine delle tabelle). La risposta non può essere anche un predittore.
- **Esito evento**: l'esito di cui si stima la probabilità; il dialogo propone il secondo nell'ordine del foglio. Scegliere l'altro esito cambia il segno di tutti i coefficienti e dà probabilità complementari (con λ fisso; con la validazione incrociata cambiano anche i fold, vedi sotto).
- **Standardizza predittori** (spuntato nelle ricette nuove): ogni predittore è centrato e diviso per la sua **deviazione standard della popolazione** (divisore n) calcolata sulle righe da cui il modello impara. Così λ pesa allo stesso modo predittori misurati su scale diverse. Senza standardizzazione i predittori sono solo centrati e λ penalizza i coefficienti nelle unità del foglio.
- I coefficienti sono sempre riportati anche **nelle unità del foglio**: **coefficiente = βⱼ / scala**, **intercetta = β₀ − Σ media × coefficiente**, così η = intercetta + Σ coefficiente × predittore.

**La stima.** Trama usa il metodo di Newton sulla funzione obiettivo, che con λ > 0 è strettamente convessa: a ogni passo risolve il sistema con la fattorizzazione di Cholesky della matrice hessiana e accetta il passo solo se l'obiettivo scende (dimezzandolo se serve). La stima è **convergente** quando un passo intero cambia ogni coefficiente di meno di 1e-10 × (1 + |coefficiente massimo|); il riepilogo riporta le iterazioni, l'obiettivo e la componente massima del gradiente alla soluzione. Se in 200 iterazioni non converge, Trama rifiuta indicando λ (e il fold). La log-loss di ogni riga è calcolata come log(1 + e^−η) per un evento e log(1 + e^η) altrimenti, finita per ogni η finito.

**Separazione e collinearità.** Con esiti perfettamente separati o predittori collineari la stima resta finita grazie a λ; con due predittori proporzionali la penalità divide il peso in proporzione (se Segnale = 2 × Dose, il coefficiente di Segnale è il doppio di quello di Dose).

**Controlli.** Prima di calcolare, Trama rifiuta indicando il campo e la pagina del dialogo: λ non finito, zero o negativo, liste con valori ripetuti o fuori dai limiti, fold o seme non interi, la risposta usata anche come predittore, un esito evento che non è uno dei due esiti, una risposta con uno solo o più di due esiti. Dai dati rifiuta: un predittore costante nelle righe usate (con il nome del campo e della colonna), numeri così grandi che i loro quadrati non sono più finiti, più fold di quante righe abbia l'esito meno frequente. Non sono riportati errori standard, valori p né intervalli: le formule della logistica ordinaria non valgono per una stima penalizzata.

## Come scegliere λ

*Scelta di lambda* ha due modi.

- **λ fisso**: il modello usa il valore scritto in *Lambda* (per esempio `2` o `1e-3`; virgola e punto decimale sono accettati).
- **Scegli λ con validazione incrociata** (predefinito): si prova ogni valore della lista *Valori di lambda* (da 2 a 32 valori distinti maggiori di zero, separati da punto e virgola; predefinito 0,01; 0,1; 1; 10; 100; 1000) **sugli stessi fold stratificati**.

I fold si formano così, separatamente per i due esiti: le righe con y = 0, nell'ordine del foglio, sono permutate con `random.Random(seme).shuffle` di Python, poi con lo stesso generatore le righe con y = 1. Le righe vengono distribuite a turno: la riga in posizione *i* dei non eventi va nel fold (*i* mod K) + 1, e gli eventi proseguono la numerazione da dove sono finiti i non eventi (la riga in posizione *j* degli eventi va nel fold ((numero di non eventi + *j*) mod K) + 1). K è il numero di fold, da 2 a 10, predefinito 5; seme predefinito 20261215. Ogni fold ha così entrambi gli esiti, e **stessi dati e stesso seme danno gli stessi fold**, anche dopo aver salvato e riaperto il progetto. Siccome la distribuzione parte dai non eventi, cambiare l'esito evento cambia i fold.

In ogni fold centri e scale si calcolano dalle **sole righe di addestramento** e si applicano alle righe lasciate fuori. Poi

    log-loss media(λ) = Σ log-loss fuori fold / N

sommando le righe lasciate fuori di **tutti** i fold (N righe complete). Si sceglie la **log-loss media minima**; valori entro 1e-12 relativo dal minimo contano come uguali e vince il **λ più piccolo**. Il modello finale si stima con il λ scelto su tutte le righe complete. In *Confronto λ* c'è anche il punteggio di Brier fuori fold, solo come informazione.

**Attenzione:** questa validazione incrociata serve a **scegliere λ**. La sua log-loss è misurata dopo aver fatto la scelta sugli stessi dati, quindi non è una validazione esterna del modello finale.

In ogni fold i λ si stimano dal più grande al più piccolo e ogni soluzione fa da punto di partenza per la successiva: il risultato è lo stesso minimo (ogni stima deve convergere), con meno iterazioni. Se un predittore è costante nelle righe di addestramento di un fold (succede quando varia solo nelle righe lasciate fuori), in quel fold il suo coefficiente è zero; il riepilogo lo nomina alla voce *Costante in un blocco di addestramento*, per esempio `Extra (fold 2)`.

## Previsioni su un secondo foglio

Nella pagina **Previsioni** del dialogo si può scegliere un altro foglio del progetto (*Foglio di previsione*), indicare per ogni predittore la **colonna** che lo contiene (Trama propone solo una colonna con lo stesso nome) e una colonna di *Etichette di riga della previsione*. Ogni riga non vuota del foglio riceve predittore lineare e P(evento) calcolati con centri, scale e coefficienti del modello finale. Una riga con una cella vuota è **incompleta**, con una cella esclusa è **esclusa**, con un testo o un numero non finito ha un **valore non valido**; in ogni caso resta in tabella con il motivo e senza probabilità.

Modificare **solo** il foglio di previsione aggiorna le probabilità **senza rifare la stima**. Rinominare il foglio di previsione non rompe il collegamento.

## Il dialogo

Tre pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni casella. Il dialogo sta in 1024×768.

1. **Dati.** *Risposta*, *Esito evento*, l'elenco dei *Predittori* (spunta, e Su/Giù per l'ordine), *Etichette di riga* (copiate nelle tabelle per riga, non entrano nel modello). Sotto l'elenco si leggono la risposta, i predittori e le righe complete.
2. **Modello.** *Standardizza predittori*, *Scelta di lambda*, *Lambda* (solo con λ fisso), *Valori di lambda*, *Fold*, *Seme* e *Grafico collegato* (solo con la validazione incrociata).
3. **Previsioni.** *Foglio di previsione*, la tabella predittore → colonna, *Etichette di riga della previsione*.

Un errore riporta il dialogo sulla pagina e sul campo giusti, senza avviare alcun calcolo.

## Righe usate, escluse e incomplete

Contano la risposta e i predittori scelti. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, è **incompleta** se manca un valore, ha un **valore non valido** se una cella contiene un testo o un numero non finito (con il valore nel motivo), **usata** altrimenti, in quest'ordine. Le righe non usate restano in *Previsioni* con stato e motivo e non entrano nei fold: escludere una riga ridistribuisce i fold sulle righe rimaste.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo** | risposta, esito evento e altro esito, predittori, standardizzazione e scala, scelta di λ, λ usato, valori provati, fold, seme, log-loss della validazione incrociata, predittori costanti in un fold, righe usate / eventi / non eventi / incomplete / con valori non validi / escluse, log-loss e punteggio di Brier di addestramento, obiettivo penalizzato, stato della stima, iterazioni, gradiente massimo, numero di stime di Newton |
| **Coefficienti** | intercetta e un coefficiente per predittore nelle unità del foglio, il coefficiente penalizzato (sulla scala su cui agisce λ), centro e scala di ogni predittore |
| **Previsioni** | una riga per ogni riga del foglio: riga di origine, etichetta, stato, fold, esito osservato, evento (0/1), predittore lineare, P(evento), P(evento) fuori fold del λ scelto, motivo |
| **Confronto λ** | per ogni λ provato: log-loss media e punteggio di Brier fuori fold, stato (*Scelto* o *Candidato*) |
| **Fold delle osservazioni** | il fold di ogni riga usata, l'evento e la P(evento) fuori fold per ogni λ provato |
| **Previsioni esterne** | solo con un foglio di previsione: una riga per ogni riga del foglio, con stato, predittore lineare, P(evento) e motivo |
| **Associazione delle colonne** | solo con un foglio di previsione: la colonna letta per ogni predittore |
| **Note** | modello, scala, metodo di Newton, regola dei fold, regola di scelta, limiti |

*Confronto λ* e *Fold delle osservazioni* ci sono solo con la validazione incrociata. A schermo, negli appunti e nei file ci sono **tutte le cifre** dei risultati.

Predittori categoriali, pesi, interazioni ed errori standard non sono previsti.

## Grafico collegato

Con *Grafico collegato* spuntato (solo con la validazione incrociata, una volta, al momento della creazione) Trama aggiunge il grafico **log-loss–λ**: la log-loss media fuori fold di ogni λ provato su asse X logaritmico, con il λ scelto cerchiato e i suoi valori in legenda con tutte le cifre. Il grafico legge il foglio *Confronto λ*: cambiarne titolo, stile o esportarlo **non rifà mai la stima**.

## Quando si ricalcola

| Cambia | Effetto |
| --- | --- |
| una cella o un'esclusione nella risposta o in un predittore | il modello è stimato di nuovo **una volta** |
| la ricetta (esito evento, λ, lista, fold, seme, scala, predittori) | il modello è stimato di nuovo **una volta** |
| solo il foglio di previsione, l'associazione delle colonne o le etichette | si ricalcolano solo le previsioni, **nessuna stima** |
| Annulla / Ripeti | tornano i risultati di prima senza rifare stime già fatte |
| grafico (titolo, stile, esportazione) | nessuna nuova stima |

Il calcolo si può **annullare**: si ferma tra un'iterazione di Newton e l'altra, non scrive la ricetta e non lascia risultati parziali. Un errore lascia al loro posto i risultati precedenti.

## Prestazioni

50.000 righe × 8 predittori standardizzati (due coppie quasi collineari), 10 valori di λ su 5 fold e un foglio di previsione di 50.000 righe: circa 1,15 s a cache vuota, 51 stime di Newton e 50 MiB di picco su un processore x86-64 a 4 core (`python tests/bench_ridge_logit.py`); senza partire dalla soluzione del λ precedente lo stesso calcolo richiede circa 1,41 s. Modificare il foglio di previsione ricalcola le 50.000 probabilità in circa 0,19 s senza alcuna stima (0,05 s il solo calcolo delle previsioni). L'annullamento risponde in meno di 90 ms.

## Confronto con altri programmi

I tre casi di `tests/data/ridge_logit/` (λ fisso, dati separati e collineari, validazione incrociata con foglio esterno) coincidono con l'oracolo del pacchetto (`oracolo.py`, `atteso.json`) entro 1e-8, con fold, ordine e stati identici; lo controlla `verifica.py` sulle tabelle mostrate dalla finestra. Con la stessa scala dei predittori, i coefficienti penalizzati coincidono con scikit-learn `LogisticRegression` con C = 1/λ (solver Newton–Cholesky, intercetta non penalizzata) entro 8e-14 relativo, e le probabilità entro 1e-10. La componente massima del gradiente alla soluzione è dell'ordine di 1e-14. Trama non dipende da scikit-learn.
