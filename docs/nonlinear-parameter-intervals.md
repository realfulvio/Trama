# Intervalli dei parametri nei fit non lineari

In **Analyze → Nonlinear regression → Confidence intervals**, scegli il metodo degli intervalli e il livello di confidenza dei parametri. Queste opzioni sono distinte dal livello delle bande intorno alla curva.

- **Symmetric (Wald)** usa la covarianza e i gradi di libertà del fit confermato. Il livello predefinito del 95% conserva i risultati delle ricette precedenti.
- **Profile likelihood** ristima gli altri coefficienti per ogni valore provato del parametro di interesse, mantenendo le scale residue del fit confermato. Può produrre limiti asimmetrici; non sostituisce le stime puntuali né modifica la curva stimata.

Per il profilo, Trama inverte il test extra-sum-of-squares con un parametro fissato: il limite soddisfa `SS_profile = SS_min × (1 + F(level; 1, df)/df)`, con `df = N − p`. Nei fit pesati, SS è la somma dei quadrati dei residui divisi per le scale confermate; i pesi non vengono ristimati durante il profilo. La somma dei quadrati e i gradi di libertà si riferiscono allo stesso fit indipendente. È un intervallo marginale per ciascun coefficiente, non una regione simultanea per tutti i coefficienti. L’inferenza non lineare è approssimata e presuppone errori, dopo l’eventuale divisione per le scale, indipendenti gaussiani con varianza comune.

![Dialogo italiano della vera applicazione Windows.](media/nonlinear-parameter-intervals/options-it.png)

## Risultati

Il foglio **Parameters** mantiene stima e SE e indica il livello nei nomi delle colonne dei limiti. Per il profilo e per livelli Wald diversi dal 95%, **Parameter CI status** aggiunge metodo, livello, gradi di libertà, stato e motivo di ciascun estremo.

- **Profile root**: un estremo numerico trovato dall'inversione del test.
- **Parameter bound**: l'insieme di confidenza raggiunge un vincolo del modello; quel valore non è una radice del test.
- **Unavailable**: il limite non è stato determinato, con motivo esplicito. Non viene sostituito con Wald né dichiarato infinito soltanto perché la ricerca non ha trovato una radice.

Cambiare i dati o escludere una cella ricalcola stime e intervalli. Metodo e livelli si salvano nel progetto `.alab` con valori canonici, indipendenti dalla lingua dell'interfaccia. Il calcolo del profilo avviene sul worker ed è annullabile: annullare una modifica conserva l'ultimo risultato completato.

![Stime e limiti dei parametri su dati sintetici.](media/nonlinear-parameter-intervals/results.png)

## Limiti della beta

Sono supportati **Unweighted**, una colonna di SD relative positive, **1/abs(Y)**, **1/Y²**, **1/abs(Yfit)** e **1/Yfit²**. Le SD definiscono scale di errore relative, non varianze assolute note. Cambiare la loro unità comune non cambia gli intervalli.

I pesi osservati restano quelli delle Y usate; con IRLS vengono conservate esattamente le scale dell’ultimo refit accettato. Non vengono ricostruite dal rapporto fra residui, che sarebbe indefinito dove un residuo è zero, né ricalcolate dalla curva per ciascun tentativo. Per i fit pesati il foglio degli stati aggiunge **Weighting** e **Inference**. **Final frozen weights** identifica l’inferenza condizionata ai pesi finali IRLS: l’incertezza dei pesi non viene propagata.

Con le SD inserite, un valore invalido in una riga completa dà errore sul campo SD column; con i pesi osservati, Y=0 dà errore sul campo Weighting. Le osservazioni incomplete o escluse in X, Y o nei raggruppamenti non entrano in questi controlli. Una SD mancante per un’osservazione altrimenti usata rimane invece un errore sul campo SD column. I profili possono essere calcolati anche quando non è possibile una banda della curva: sono usi diversi delle SD.

Restano necessari gradi di libertà residui positivi, dispersione residua misurabile e incertezza finita e non nulla dei coefficienti. Le ricette con profili pesati richiedono la 0.75 o successiva per essere ricalcolate.

Nella **regressione lineare segmentata**, con coefficienti liberi e automatici, Trama cerca il minimo dei residui in tutti gli intervalli fra la seconda e la penultima X distinta. La ricerca vale con minimi quadrati ordinari, SD relative o pesi ricavati dalle Y osservate. Richiede almeno quattro X distinte e gradi di libertà residui positivi. Se i dati giacciono su una retta, il punto di cambio non è stimabile. Gli intervalli Wald restano approssimati, soprattutto quando il punto di cambio coincide con una X osservata o cade al limite della ricerca.

Per il punto di cambio **X₀** di un fit segmentato indipendente e automatico, il profilo controlla l’intero intervallo stimabile della X. Il foglio **Insieme di confidenza del punto di cambio** riporta una riga per ogni componente, anche quando due intervalli sono separati da valori esclusi. La riga **X₀** nella tabella dei parametri mostra la componente che contiene la stima. **Limite dai dati** indica la seconda o la penultima X distinta quando la componente raggiunge il bordo dell’intervallo stimabile. Gli estremi interni derivano dall’inversione della soglia extra-SS. Il livello nominale usa la stessa approssimazione F dei profili dei parametri.

Nella **regressione non lineare globale** con il modello lineare segmentato e solo **X₀** condiviso, Trama confronta i minimi dei residui su tutti gli intervalli della X comune alle serie. Ogni serie mantiene intercetta e pendenze libere. Puoi limitare la ricerca con i vincoli di **X₀**. Con **Profilo di verosimiglianza**, il foglio **Insieme di confidenza del punto di cambio** riporta tutte le componenti al 95%. La tabella dei parametri riporta la componente che contiene la stima. Il foglio distingue le radici, i vincoli dell’utente e i bordi dell’intervallo stimabile. I bordi dai dati indicano il limite avvicinabile quando una delle due pendenze perde l’identificabilità. Con pesi da Y stimata, il profilo usa i pesi congelati dell’ultimo fit. Se una componente non è risolvibile numericamente, i limiti di X₀ restano vuoti e il foglio indica il motivo.

In **Global nonlinear regression**, the segmental linear model searches all intervals of the shared X range when **X₀** is the sole shared parameter and each series has a free intercept and two free slopes. Bounds on **X₀** restrict the search. With **Profile likelihood**, the **Breakpoint confidence set** sheet shows every 95% component. The parameter table shows the component containing the estimate. The sheet identifies roots, user bounds and the limits of the estimable X range. A data boundary marks the limit approached when one slope becomes unidentifiable. Fitted-response weighting uses the final frozen weights. If the set cannot be resolved numerically, the limits for X₀ are left blank and the sheet explains why.

Per gli altri coefficienti e per i fit segmentati con partenze manuali o pesi iterativi da Y stimata, la ricerca del profilo segue la soluzione locale attorno al fit confermato. Se trova un fit sensibilmente migliore, l’intervallo risulta non disponibile e il foglio degli stati riporta il motivo.

Per mantenere il lavoro limitato, sono supportate fino a 5.000 osservazioni complete e 8 parametri per fit. Tutti i gruppi e tutte le risposte della stessa richiesta condividono un budget di 20.000 valutazioni residue e 10 milioni di valori, con 32 espansioni per lato. Il raggiungimento di un limite di lavoro è riportato negli stati.

Le prove indipendenti confrontano il caso lineare con gli intervalli t OLS, il tasso di decadimento con un profilo a coefficienti lineari eliminati analiticamente e il punto medio di un 4PL con minimi quadrati separabili. Coprono anche gruppi, risposte multiple, cambi di unità, vincoli, annullamento e mancata convergenza. Questi controlli non rendono esatto un intervallo approssimato in ogni problema scientifico.

[Funzionalità](features.md) · [Compatibilità](compatibility.md)
