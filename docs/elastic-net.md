# Regressione Elastic Net

**Analizza → Regressione Elastic Net…** (inglese: Analyze → Elastic net regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, subito dopo la regressione logistica binaria ridge) stima una risposta numerica da uno o più predittori numerici con una penalità che unisce il **Lasso** (somma dei valori assoluti dei coefficienti, che porta alcuni coefficienti **esattamente a zero**) e la **ridge** (somma dei quadrati, che tiene insieme i predittori correlati). λ si fissa a mano oppure si sceglie con la validazione incrociata lungo un percorso di valori. Il modello può dare la previsione anche per le righe di un **secondo foglio** del progetto.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e i grafici in PNG, SVG e PDF. Esempio pronto: `docs/examples/Elastic-Net.alab`.

## Il modello

Con i predittori sulla scala scelta, z = (x − centro) / scala, e la risposta centrata, i coefficienti minimizzano

    ‖y − b₀ − Zb‖² / (2n) + λ · [α‖b‖₁ + (1 − α)‖b‖² / 2]

dove n è il numero di righe da cui il modello impara (tutte le righe complete per il modello finale, le righe di addestramento in ogni fold). L'**intercetta b₀ non è penalizzata**; la risposta è centrata, **mai scalata**. Il dialogo mostra sempre questa formula e la definizione di λ.

- **Risposta** numerica e da **1 a 32 predittori** numerici distinti, nell'ordine in cui li spunti (è l'ordine delle tabelle). La risposta non può essere anche un predittore. Niente pesi, niente predittori categoriali.
- **Alfa** α, in (0, 1], predefinito 0,6: è la quota della parte L1. **α = 1 è il Lasso**; valori più piccoli aggiungono il termine ridge.
- **Standardizza i predittori** (spuntato nelle ricette nuove): ogni predittore è centrato e diviso per la sua **deviazione standard della popolazione** (divisore n) delle righe da cui il modello impara, così λ pesa allo stesso modo predittori su scale diverse. Senza standardizzazione i predittori sono solo centrati (scala 1) e λ penalizza i coefficienti nelle unità del foglio.
- I coefficienti sono sempre riportati anche **nelle unità del foglio**: **coefficiente = coefficiente penalizzato / scala**, **intercetta = media della risposta − Σ centro × coefficiente**. La colonna *Selezione* distingue *Selezionato*, *Esattamente zero* (azzerato dalla penalità), *Costante (zero)* e, per l'intercetta, *Non penalizzata*.

**La stima.** Trama usa la discesa per coordinate cicliche con soglia morbida (soft thresholding) sulla forma di Gram Z'Z/n, nell'ordine dei predittori. Quando la variazione di uno sweep, scalata per la deviazione standard della risposta, scende sotto 1e-9, Trama risolve esattamente il sistema sul supporto con i segni trovati e tiene la soluzione se segni e condizioni delle altre coordinate sono rispettati; altrimenti continua gli sweep fino a 1e-14. **Ogni stima deve rispettare le condizioni KKT su tutte le coordinate** entro 1e-9 (scalate per la deviazione standard della risposta e per la più grande √(Z'Z/n)ⱼⱼ), altrimenti l'analisi si ferma: se in 100.000 sweep non ci arriva, Trama rifiuta indicando λ, il fold, gli sweep, l'ultima variazione e la violazione KKT. Il riepilogo riporta l'obiettivo, gli sweep e la violazione KKT più grande della stima scelta; *Percorso dei coefficienti* le riporta per ogni λ.

**Predittori costanti.** Un predittore costante nelle righe usate ha coefficiente **esattamente zero** e resta in tabella (*Costante (zero)*), con una nota. Se è costante solo nelle righe di addestramento di un fold, è zero solo in quel fold e il riepilogo lo nomina alla voce *Costante in un blocco di addestramento*, per esempio `X3 (fold 2)`.

**Predittori collineari.** Con α < 1 l'obiettivo è strettamente convesso e la soluzione è unica (due colonne identiche ricevono lo stesso coefficiente). Con il **Lasso** e predittori collineari (o duplicati) il minimo dell'obiettivo e i valori previsti sono unici, ma la divisione del coefficiente tra le colonne collineari no: il riepilogo lo segnala alla voce *Coefficienti unici* (*Non garantita*) e una nota lo spiega.

**Controlli.** Prima di calcolare, Trama rifiuta indicando il campo e la pagina del dialogo: α fuori da (0, 1] o non numerico, λ non finito, zero o negativo, liste di λ con valori ripetuti o fuori dai limiti, fold o seme non interi, la risposta usata anche come predittore, una colonna dei fold mancante o usata come risposta o predittore. Dai dati rifiuta: una risposta costante, meno di 2 righe complete, una colonna dei fold con valori che non sono interi da 1 a 10, con un solo fold o con un fold senza righe, più fold delle righe complete, numeri così grandi da non dare un calcolo stabile. Non sono riportati **valori p** né intervalli dei minimi quadrati ordinari: non valgono per coefficienti scelti da una penalità.

## Come scegliere λ

*Scelta di lambda* ha due modi.

- **λ fisso**: una sola stima con il valore scritto in *Lambda* (per esempio `0,4` o `1e-3`; virgola e punto decimale sono accettati). Non c'è percorso, non c'è validazione e non si creano grafici.
- **Scegli λ con la validazione incrociata** (predefinito): si usa la lista *Valori di lambda* (da 2 a 100 valori distinti maggiori di zero, separati da punto e virgola; predefinito 10; 3; 1; 0,3; 0,1; 0,03; 0,01; 0,003; 0,001), sempre **dal più grande al più piccolo**: ogni stima parte dalla soluzione del λ precedente (partenza a caldo), una volta su tutte le righe complete (*Percorso dei coefficienti*) e una volta in ogni fold.

**I fold** (pagina *Validazione*) si formano in due modi.

- **Casuale con seme**: le righe complete, nell'ordine del foglio, sono permutate con `random.Random(seme).shuffle` di Python e la riga in posizione *i* della permutazione va nel fold (*i* mod K) + 1. K da 2 a 10, predefinito 5; seme predefinito 20261215. **Stessi dati e stesso seme danno gli stessi fold**, anche dopo aver salvato e riaperto il progetto.
- **Da una colonna dei fold**: una colonna del foglio con numeri interi **da 1 a K** (K da 2 a 10), con **ogni fold presente** tra le righe complete. La colonna non è un predittore; una riga con la cella del fold vuota, esclusa o non valida non è usata. Se la colonna manca Trama rifiuta: **non ripiega mai sul seme**. Il fold di ogni riga è nella tabella *Previsioni fuori campione*.

In ogni fold centri e scale si calcolano dalle **sole righe di addestramento** e n è il loro numero. Per ogni λ:

    MSE del fold k = media dei quadrati degli errori fuori fold delle righe del fold k
    MSE medio = media aritmetica dei K MSE dei fold (ogni fold pesa uguale)
    SE = deviazione standard campionaria (divisore K − 1) dei K MSE / √K

La **regola per lambda** sceglie una riga del percorso:

- **MSE medio minimo**: il λ **più grande** tra quelli con l'MSE medio più piccolo (entro 1e-12 relativo);
- **Un errore standard**: il λ **più grande** con MSE medio ≤ MSE medio minimo + il suo SE.

Il riepilogo riporta i λ di entrambe le regole; il modello usa quello della regola scelta. **Cambiare la regola non ripete nessuna stima**: si legge un'altra riga del percorso già calcolato. Una stima del percorso che non converge ferma l'analisi con il motivo: Trama non sceglie mai il minimo tra risultati parziali.

**Attenzione:** questa validazione incrociata serve a **scegliere λ**. Il suo MSE è misurato dopo aver fatto la scelta sugli stessi dati, quindi non è una validazione esterna del modello finale.

## Previsioni su un secondo foglio

Nella pagina **Previsione** del dialogo si può scegliere un altro foglio del progetto (*Foglio di previsione*), indicare per ogni predittore la **colonna** che lo contiene (Trama propone solo una colonna con lo stesso nome; due predittori non possono leggere la stessa colonna) e una colonna di *Etichette di riga della previsione*. Ogni riga non vuota del foglio riceve la previsione calcolata con i coefficienti del modello finale. Una riga con una cella vuota è **incompleta**, con una cella esclusa è **esclusa**, con un testo o un numero non finito ha un **valore non valido**; in ogni caso resta in tabella con il motivo e **senza previsione** (mai uno zero al posto di un valore mancante).

Modificare **solo** il foglio di previsione aggiorna le previsioni **senza rifare la stima**. Rinominare il foglio di previsione non rompe il collegamento; un foglio usato da un'analisi non si può eliminare. Se il foglio di previsione non c'è più (per esempio in un progetto incompleto), le previsioni dell'ultimo calcolo restano con stato **Obsoleta** e il motivo, e il modello resta valido.

## Il dialogo

Cinque pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni casella. Il dialogo sta in 1024×768.

1. **Dati.** *Risposta*, l'elenco dei *Predittori* (spunta, e Su/Giù per l'ordine), *Etichette di riga* (copiate nelle tabelle per riga, non entrano nel modello). Sotto l'elenco si leggono la risposta, i predittori e le righe complete.
2. **Penalizzazione.** L'obiettivo, *Alfa*, *Standardizza i predittori*, *Scelta di lambda*, *Lambda* (solo con λ fisso), *Valori di lambda* (solo con la validazione incrociata).
3. **Validazione.** *Assegnazione dei fold*, *Fold* e *Seme* (casuale) oppure *Colonna dei fold*, *Regola per lambda*. Con λ fisso la pagina spiega che non c'è validazione e le caselle restano disattivate.
4. **Previsione.** *Foglio di previsione*, la tabella predittore → colonna, *Etichette di riga della previsione*.
5. **Grafici.** *Grafici collegati* (solo con la validazione incrociata).

Un errore riporta il dialogo sulla pagina e sul campo giusti, senza avviare alcun calcolo.

## Righe usate, escluse e incomplete

Contano la risposta, i predittori e, se c'è, la colonna dei fold. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, è **incompleta** se manca un valore, ha un **valore non valido** se una cella contiene un testo o un numero non finito (con il valore nel motivo), **usata** altrimenti, in quest'ordine. Le righe sono escluse prima di formare i fold. Le righe non usate restano in *Osservati, stime e residui* con stato, motivo e identità della riga.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo** | risposta, predittori, α, standardizzazione e scala, centro della risposta, scelta di λ, λ usato, regola, λ del minimo e di un errore standard, valori provati, assegnazione e numero dei fold, colonna dei fold, MSE medio e SE della validazione incrociata, λ con tutti i coefficienti a zero, predittori costanti in un fold, righe usate / incomplete / con valori non validi / escluse, coefficienti diversi da zero, coefficienti unici, R² e RMSE di addestramento, obiettivo, stato della stima, sweep, violazione KKT massima, percorsi stimati, stato delle previsioni esterne |
| **Coefficienti** | intercetta e un coefficiente per predittore nelle unità del foglio, il coefficiente penalizzato (sulla scala su cui agisce λ), la selezione, centro e scala di ogni predittore |
| **Percorso dei coefficienti** | per ogni λ, dal più grande al più piccolo: regola, stato (*Scelto* o *Candidato*), coefficienti diversi da zero, intercetta e coefficienti nelle unità del foglio, obiettivo, sweep, violazione KKT massima |
| **Osservati, stime e residui** | una riga per ogni riga del foglio: riga di origine, identità, etichetta, stato, fold, osservato, stimato, residuo, previsione e residuo fuori fold del λ scelto, motivo |
| **Validazione incrociata** | per ogni λ: MSE medio, SE, MSE di ogni fold, coefficienti diversi da zero, regola, stato |
| **Previsioni fuori campione** | il fold di ogni riga usata, l'osservato e la previsione fuori fold per ogni λ provato |
| **Previsioni esterne** | solo con un foglio di previsione: una riga per ogni riga del foglio, con identità, etichetta, stato, previsione e motivo |
| **Associazione delle colonne** | solo con un foglio di previsione: la colonna letta per ogni predittore |
| **Note** | obiettivo, scala, algoritmo e tolleranze, fold, regole, limiti |

*Percorso dei coefficienti*, *Validazione incrociata* e *Previsioni fuori campione* ci sono solo con la validazione incrociata. A schermo, negli appunti e nei file ci sono **tutte le cifre** dei risultati.

## Grafici collegati

Con *Grafici collegati* spuntato (solo con la validazione incrociata, una volta, al momento della creazione) Trama aggiunge due grafici:

- **Percorso dei coefficienti**: una linea per predittore, il coefficiente nelle unità del foglio a ogni λ, con lo zero segnato;
- **MSE medio–λ**: l'MSE medio di ogni λ con le barre ±1 SE e una linea punteggiata all'MSE minimo + il suo SE.

Entrambi hanno l'asse λ **logaritmico** e due linee verticali per i λ delle due regole, con i valori in legenda con tutte le cifre; il λ usato dal modello è la linea continua più scura. I grafici leggono i fogli *Percorso dei coefficienti* e *Validazione incrociata*: cambiarne titolo, stile o esportarli **non rifà mai la stima**, e si riaprono entrambi con il progetto.

## Quando si ricalcola

| Cambia | Effetto |
| --- | --- |
| una cella o un'esclusione nella risposta, in un predittore o nella colonna dei fold | i percorsi sono stimati di nuovo **una volta** |
| α, standardizzazione, λ o lista, fold, seme, colonna dei fold, predittori | i percorsi sono stimati di nuovo **una volta** |
| la regola per lambda | si legge un'altra riga del percorso, **nessuna stima** |
| solo il foglio di previsione, l'associazione delle colonne o le etichette | si ricalcolano solo le previsioni, **nessuna stima** |
| Annulla / Ripeti | tornano i risultati di prima senza rifare stime già fatte |
| grafici (titolo, stile, esportazione) | nessuna nuova stima |

Il calcolo si può **annullare**: si ferma ogni 32 sweep, non scrive la ricetta, non lascia risultati parziali né percorsi a metà in memoria. Un errore lascia al loro posto i risultati precedenti.

## Prestazioni

50.000 righe × 8 predittori standardizzati (scale molto diverse, due coppie quasi collineari), α 0,5, 20 valori di λ da 10 a 1e-4 su 5 fold e un foglio di previsione di 50.000 righe, 3 ripetizioni su un processore x86-64 a 4 core (`python tests/bench_elastic_net.py`): circa 2,3 s a cache vuota (mediana; da 1,8 a 2,8 s), 6 percorsi; senza partenza a caldo circa 2,8 s. Cambiare la regola costa circa 0,2 s senza stime, come una nuova previsione dopo una modifica del foglio di previsione. Il picco di memoria tracciata è di circa 50 MiB: Trama lavora sulla forma di Gram p × p e non costruisce mai matrici n × n. L'annullamento risponde in meno di 60 ms.

## Confronto con altri programmi

I casi di `tests/data/elastic_net/` (α 0,6 con λ 0,4, Lasso senza standardizzazione, solo intercetta con λ 100, validazione incrociata con colonna dei fold e foglio esterno, con le due regole) coincidono con l'oracolo del pacchetto (`oracolo.py`, `atteso.json`) entro 1e-8, con fold, ordine e stati identici; lo controlla `verifica.py` sulle tabelle del motore e su quelle mostrate dalla finestra. Con la stessa scala dei predittori, i coefficienti penalizzati coincidono con scikit-learn `ElasticNet` (alpha = λ, l1_ratio = α) entro 2e-13 relativo, con gli stessi coefficienti esattamente a zero e un obiettivo mai più alto. Trama non dipende da scikit-learn.
