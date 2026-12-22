# Regressione logistica binaria Elastic Net

**Analisi → Regressione → Regressione logistica binaria Elastic Net…** (inglese: Analyze → Regression → Binary elastic net logistic regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, subito dopo la regressione Elastic Net) stima la probabilità di un esito su due da 1 a 32 predittori numerici con una penalità che unisce la parte lasso (somma dei valori assoluti, porta coefficienti esattamente a zero) e la parte ridge (somma dei quadrati, tiene la stima finita con predittori collineari o esiti separati). λ si fissa a mano oppure si sceglie con la validazione incrociata, su fold stratificati con un seme o letti da una colonna del foglio. Il modello può dare la probabilità anche per le righe di un **secondo foglio** del progetto.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Logistica-Elastic-Net.alab`.

## Il modello

L'esito scelto come *Esito evento* vale y = 1, l'altro y = 0. Ogni predittore è standardizzato, z = (x − media) / scala, con la **deviazione standard della popolazione** (divisore n) calcolata sulle righe da cui il modello impara. Con η = b₀ + z b i coefficienti minimizzano

    Σ [ log(1 + e^η) − y η ] + λ [ α Σ|bⱼ| + (1 − α) Σ bⱼ² / 2 ]

cioè la **somma** delle log-loss delle righe più la penalità. L'**intercetta b₀ c'è sempre e non è penalizzata**. P(evento) = 1 / (1 + e^−η). Log-loss e probabilità sono calcolate in forme che restano esatte per η molto grandi o molto piccoli.

- **Risposta** con esattamente **due esiti** (testo, numeri o vero/falso) e da **1 a 32 predittori** numerici distinti, nell'ordine in cui li spunti (è l'ordine delle tabelle). La risposta non può essere anche un predittore.
- **Esito evento**: l'esito di cui si stima la probabilità; il dialogo propone il secondo nell'ordine del foglio. Scegliere l'altro esito cambia il segno di tutti i coefficienti e dà probabilità complementari.
- **Alfa** (α, predefinito 0,5) è la quota della parte lasso, **da 0 a meno di 1**. Con α = 0 resta la sola penalità ridge e il risultato coincide con la *Regressione logistica binaria ridge* con predittori standardizzati e lo stesso λ. **α = 1 (lasso puro) non è proposto**: con predittori duplicati o collineari la soluzione non è unica e due programmi corretti possono dare coefficienti diversi. Il dialogo lo rifiuta sul campo Alfa e suggerisce un valore sotto 1, per esempio 0,95.
- **Unità di λ.** λ moltiplica la penalità aggiunta alla **somma** delle log-loss, non alla media, come nella logistica binaria ridge di Trama. Un programma che usa la log-loss media (per esempio glmnet) ha λ = λ di Trama / n, con n le righe di addestramento. Il dialogo lo ricorda accanto ai campi di λ.
- I coefficienti sono riportati **standardizzati** (b, la scala su cui agisce λ) e **nelle unità del foglio**: coefficiente = bⱼ / scala, intercetta = b₀ − Σ centro × coefficiente, così η = intercetta + Σ coefficiente × predittore. La colonna *Selezione* dice quali coefficienti sono a zero.

**La stima.** Trama usa un metodo di Newton prossimale. A ogni iterazione la log-loss è approssimata con il suo modello quadratico; il modello con la penalità si minimizza con la **discesa ciclica per coordinate con soglia morbida**, seguita dalla soluzione esatta sul supporto con i segni trovati. Il passo si accetta con una ricerca lineare a dimezzamenti. Una stima è accettata solo se

- il **residuo massimo delle condizioni di Karush–Kuhn–Tucker** dell'obiettivo in somma, diviso per n, non supera **1e-9**: per l'intercetta e per ogni coefficiente diverso da zero il gradiente si annulla, per ogni coefficiente a zero il gradiente della parte liscia sta entro ±λα;
- l'ultimo passo intero non cambia alcun coefficiente di più di 1e-10 × (1 + il coefficiente più grande).

Al massimo 100 iterazioni di Newton e 10 000 passate per coordinate per iterazione; se la stima non arriva al criterio, l'analisi si ferma indicando λ e fold, senza risultati parziali. La tabella **Convergenza** riporta per ogni stima iterazioni, passate, residuo KKT / n, obiettivo e coefficienti non nulli. Il riepilogo riporta anche il **λ con tutti i coefficienti nulli** (max |zᵀ(y − ȳ)| / α sulle righe usate), utile per scegliere la lista di λ.

**Separazione e collinearità.** Con esiti perfettamente separati o predittori collineari la stima resta finita perché la parte ridge (α < 1) è sempre presente; con due predittori identici il peso si divide in parti uguali.

**Controlli.** Prima di calcolare, Trama rifiuta indicando il campo e la pagina del dialogo (il campo resta segnato finché non lo correggi): α fuori da [0, 1) o uguale a 1, λ non finito, zero o negativo, liste di λ con meno di 2 o più di 100 valori o con valori ripetuti, fold o seme non interi, la risposta usata anche come predittore, un esito evento che non è uno dei due esiti, una risposta con uno solo o più di due esiti. Dai dati rifiuta: un predittore costante nelle righe usate, oppure costante nelle righe di addestramento di un fold (con il nome della colonna e il numero del fold), numeri così grandi che i loro quadrati non sono più finiti, un fold il cui addestramento non contiene entrambi gli esiti. Non sono riportati errori standard, valori p né intervalli: le formule della logistica ordinaria non valgono per una stima penalizzata.

## Come scegliere λ

*Scelta di lambda* (pagina **Penalità**) ha due modi.

- **λ fisso**: il modello usa il valore scritto in *Lambda* (per esempio `2` o `1e-3`; virgola e punto decimale sono accettati).
- **Scegli λ con validazione incrociata** (predefinito): si prova ogni valore della lista *Valori di lambda* (da 2 a 100 valori distinti maggiori di zero, separati da punto e virgola; predefinito 0,01; 0,1; 1; 10; 100; 1000) **sugli stessi fold**.

I fold (pagina **Validazione**) si formano in uno di due modi.

- **Stratificata, con seme** (predefinito): le righe complete dell'altro esito, poi quelle dell'esito evento, ciascuna nell'ordine del foglio, sono mescolate con un unico `random.Random(seme)` di Python e distribuite a turno nei fold; la seconda lista riparte da dove finisce la prima. È la stessa regola della logistica binaria ridge. K da 2 a 10, predefinito 5; seme predefinito 20261216. Ogni esito deve avere almeno K righe complete. Stessi dati e stesso seme danno gli stessi fold, anche dopo aver salvato e riaperto il progetto.
- **Da una colonna dei fold**: una colonna di interi da 1 a K (K da 2 a 10, ogni numero presente almeno una volta) dice in quale fold va ogni riga. La colonna è riservata alla validazione: non può essere la risposta né un predittore. Una riga con la cella vuota è incompleta.

In ogni fold **centri e scale si calcolano dalle sole righe di addestramento** e si applicano alle righe lasciate fuori; nessuna informazione delle righe lasciate fuori entra nella stima del fold. Ogni riga completa è prevista **una volta per ogni λ**, dal fold in cui è lasciata fuori, e

    log-loss media(λ) = Σ log-loss fuori fold / N

sommando le righe lasciate fuori di **tutti** i fold (N righe complete), anche quando i fold hanno dimensioni diverse. Si sceglie la **log-loss media minima**; se due valori differiscono al più di 1e-12 si sceglie il **λ più grande** (il modello più semplice). Il modello finale si stima con il λ scelto su tutte le righe complete. In *Confronto λ* c'è anche il punteggio di Brier fuori fold, solo come informazione.

In ogni fold, e sulle righe complete, i λ si stimano **dal più grande al più piccolo**; ogni stima parte dalla soluzione del λ precedente **delle stesse righe** (mai da quella di un altro fold). Il risultato è lo stesso minimo, certificato dal controllo KKT, con meno iterazioni.

**Attenzione:** questa validazione incrociata serve a **scegliere λ**. La sua log-loss è misurata dopo aver fatto la scelta sugli stessi dati, quindi non è una validazione esterna del modello finale.

## Previsioni su un secondo foglio

Nella pagina **Previsioni** del dialogo si può scegliere un altro foglio del progetto (*Foglio di previsione*), indicare per ogni predittore la **colonna** che lo contiene (Trama propone solo una colonna con lo stesso nome) e una colonna di *Etichette di riga della previsione*. Ogni riga non vuota del foglio riceve predittore lineare e P(evento) calcolati con centri, scale e coefficienti del modello finale. Una riga con una cella vuota è **incompleta**, con una cella esclusa è **esclusa**, con un testo o un numero non finito ha un **valore non valido**; in ogni caso resta in tabella con il motivo e senza probabilità.

Modificare **solo** il foglio di previsione aggiorna le probabilità **senza rifare la stima**; anche cambiare lo stile del grafico o le etichette non la rifà. La stima si rifà quando cambiano le righe usate, l'esito evento, α, λ o la lista, i fold o la colonna dei fold. Rinominare il foglio di previsione non rompe il collegamento. Se il foglio non c'è più, Trama non lo sostituisce con un altro foglio che porta lo stesso nome: le previsioni esterne restano con lo stato **Obsoleta** e una nota dice quale foglio manca, mentre la stima non cambia.

## Il dialogo

Cinque pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni casella. Il dialogo sta in 1024×768.

1. **Dati.** *Risposta*, *Esito evento*, l'elenco dei *Predittori* (spunta, e Su/Giù per l'ordine), *Etichette di riga* (copiate nelle tabelle per riga, non entrano nel modello). Sotto l'elenco si leggono la risposta, i predittori e le righe complete.
2. **Penalità.** La funzione obiettivo, *Alfa*, *Scelta di lambda*, *Lambda* (solo con λ fisso), *Valori di lambda* (solo con la validazione incrociata) e l'unità di λ.
3. **Validazione.** *Assegnazione dei fold*, *Fold* e *Seme* (stratificata) oppure *Colonna dei fold*.
4. **Previsioni.** *Foglio di previsione*, la tabella predittore → colonna, *Etichette di riga della previsione*.
5. **Grafico.** *Grafico collegato*: aggiunge una volta il grafico della log-loss fuori fold in funzione di λ (asse logaritmico) con il λ scelto cerchiato. Solo con la validazione incrociata.

Un errore riporta il dialogo sulla pagina e sul campo giusti, con il messaggio in alto e un segno sotto il campo, senza avviare alcun calcolo.

## Righe usate, escluse e incomplete

Contano la risposta, i predittori scelti e, se usata, la colonna dei fold. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, è **incompleta** se manca un valore, ha un **valore non valido** se una cella contiene un testo o un numero non finito (con il valore nel motivo), **usata** altrimenti, in quest'ordine. Le righe non usate restano in *Previsioni* con stato e motivo e non entrano nei fold.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo** | risposta, esito evento e altro esito, predittori, α, scala, scelta di λ, λ usato, valori provati, assegnazione e numero dei fold, seme o colonna, log-loss della validazione incrociata, λ con tutti i coefficienti nulli, righe usate / eventi / non eventi / incomplete / con valori non validi / escluse, coefficienti non nulli, log-loss e punteggio di Brier di addestramento, obiettivo penalizzato, stato, iterazioni, passate, residuo KKT / n, numero di stime |
| **Coefficienti** | intercetta e un coefficiente per predittore nelle unità del foglio, il coefficiente standardizzato, la selezione (*Selezionato*, *Esattamente zero*, *Non penalizzata*), centro e scala di ogni predittore |
| **Percorso dei coefficienti** | per ogni λ della ricetta, stimato su tutte le righe complete: stato, coefficienti non nulli, intercetta e coefficienti nelle unità del foglio, obiettivo, residuo KKT / n |
| **Confronto λ** | per ogni λ provato: log-loss media e punteggio di Brier fuori fold, coefficienti non nulli del modello su tutte le righe, stato (*Scelto* o *Candidato*) |
| **Fold** | per ogni fold: righe lasciate fuori, eventi, non eventi, righe di addestramento, log-loss media al λ scelto |
| **Convergenza** | una riga per ogni stima (ogni fold e λ, poi tutte le righe): iterazioni di Newton, passate per coordinate, residuo KKT / n, obiettivo, coefficienti non nulli, stato |
| **Previsioni** | una riga per ogni riga del foglio: riga di origine, etichetta, stato, fold, esito osservato, evento (0/1), predittore lineare, P(evento), P(evento) e log-loss fuori fold del λ scelto, motivo |
| **Previsioni fuori fold** | il fold di ogni riga usata, l'evento e la P(evento) fuori fold per ogni λ provato |
| **Previsioni esterne** | solo con un foglio di previsione: una riga per ogni riga del foglio, con stato, predittore lineare, P(evento) e motivo |
| **Associazione delle colonne** | solo con un foglio di previsione: la colonna letta per ogni predittore |
| **Note** | modello, scala, metodo e criteri di arresto, regola dei fold, percorso, scelta di λ, limiti |

*Percorso dei coefficienti* con un λ fisso ha una sola riga; *Confronto λ*, *Fold* e *Previsioni fuori fold* ci sono solo con la validazione incrociata. A schermo, negli appunti e nei file ci sono **tutte le cifre** dei risultati.

Predittori categoriali, pesi, interazioni, α = 1 ed errori standard non sono previsti.

## Verifica

Il pacchetto di accettazione (`tests/data/enet_logit/`) contiene i dati, un oracolo indipendente e il verificatore. `python tests/enet_logit_adapter.py CARTELLA` scrive `CARTELLA/motore.json` dai risultati del motore; `python tests/data/enet_logit/verifica.py CARTELLA/motore.json` lo confronta con `atteso.json` (cinque casi, tolleranza 1e-8). Lo stesso confronto si fa sui valori mostrati dalla finestra e sul grafico collegato con `python -m trama_qt.enet_logit_smoke CARTELLA` (`finestra.json`). Se R e il pacchetto glmnet sono installati, `Rscript glmnet_riferimento.R glmnet.json` (dalla cartella del pacchetto) rifà i cinque casi con glmnet (`standardize = FALSE` sulla standardizzazione di Trama, λ_R = λ / n) e `python confronto_glmnet.py motore.json glmnet.json` li confronta a 1e-7.
