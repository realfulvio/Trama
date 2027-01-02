# Funzionalità di Trama

[Presentazione](../README.md) · [Guida rapida](getting-started.md) · [Compatibilità](compatibility.md)

Trama collega dati, analisi, grafici e layout in un progetto locale. Consulta le [novità della 0.154.0 beta](release-154.md). I dialoghi e i risultati descrivono le opzioni e i limiti dei singoli metodi.

Il [confronto di due varianze](variance-ratio-079.md) offre intervalli esatti e una figura facoltativa.

Le [famiglie di esperimenti](experiment-families.md) si duplicano o si salvano come progetto autonomo con tutto ciò da cui dipendono.

Le [analisi collegate](analysis-chains.md) usano una tabella di risultati come ingresso di un’analisi successiva e propagano le modifiche alla sorgente. La copia indipendente **Usa risultato come dati** rimane disponibile.

Le [ricette gerarchiche ZIP supportate](hierarchical-import.md) diventano analisi native modificabili: trasformazioni, clustering di righe e colonne, heat map e report si ricalcolano dai dati importati. La formattazione nativa non riproduce ogni dettaglio del documento originale.

In Classica Qt puoi [ordinare le righe del foglio](worksheet-sort-rows.md) per una colonna sorgente, X o titolo di riga.

## Interfaccia

Una [schermata di avvio con cerchio animato](startup-screen.md) accompagna il caricamento e si chiude quando la finestra principale è pronta.

**Impostazioni → Tema…** permette di scegliere Tema standard o Tema Moderno. Standard rimane il predefinito. Moderno dispone griglia, anteprima del grafico e ispettore nello stesso spazio; il tema si applica al prossimo avvio e non cambia dati, analisi o figure esportate. [Guida ai temi](interface-themes.md).

L’[editor delle legende](graph-legends.md) modifica titolo, colonne, cornice ed etichette dei grafici nativi con anteprima. Il [riordino visivo delle serie](series-drawing-order.md) sceglie l’ordine di disegno con campioni, trascinamento a blocchi e anteprima isolata ([English](series-drawing-order.en.md)).

## Tabelle e progetti

- Tabelle XY, Column, Grouped, Nested, Contingency, Survival, Parts of whole e Multiple variables.
- Selezione di intervalli, repliche in sottocolonne, copia/incolla con Excel, incolla speciale e trasposizione, annulla/ripeti ed esclusione di celle.
- [Trova righe duplicate](duplicate-rows.md) confrontando fino a cinque colonne e naviga tra le occorrenze. [Guida in inglese](duplicate-rows.en.md).
- [Trova e sostituisci nelle celle](cell-search.md), con ricerca nei risultati e anteprima delle modifiche in blocco.
- [Formattazione condizionale](worksheet-conditional-formatting.md) per evidenziare le celle in base ai valori e riportare gli sfondi in stampa e PDF.
- Formule nel foglio, [ispettore delle dipendenze delle formule](formula-dependencies.md) ([English](formula-dependencies.en.md)), costanti dai fogli Info, risultati riutilizzabili come dati, più progetti e navigazione fra fogli.
- Importazione CSV, TSV e XLSX; salvataggio di dati, ricette e presentazione nel formato `.alab`.
- Fogli collegati al file CSV/TSV di origine: *File → Aggiorna da file…* rilegge il file solo su richiesta, mostra righe aggiunte, modificate, rimosse e spostate (con colonna chiave e conflitti decisi riga per riga) e applica tutto in un solo passo annullabile ([source-link.md](source-link.md)). Lo stesso collegamento vale per un foglio di una cartella `.xlsx`, scelto per nome, con riga d'intestazione o lettura per posizione ([source-link-xlsx.md](source-link-xlsx.md)).
- [Rimodella lungo e largo](reshape-long-wide.md) trasforma la struttura di un foglio con anteprima e conserva la corrispondenza con le righe di origine.
- La [tabella pivot](pivot-table.it.md) riassume un foglio per una, due o tre chiavi in riga e una chiave in colonna, con più misure in ordine (conteggio righe, N, somma, media, mediana, DS, minimo, massimo), totali calcolati dalle righe sottostanti, chiavi mancanti omesse o tenute come livello a sé, anteprima con i limiti controllati prima del calcolo e, per ogni cella, le righe del foglio da cui viene.

## Confronti e inferenza

Il [test di permutazione per la differenza tra medie](mean-permutation-test.md) supporta campioni indipendenti e appaiati, enumerazione esatta e Monte Carlo riproducibile. Il [test di Yuen per medie troncate](yuen-trimmed-means.md) confronta due campioni indipendenti con medie troncate, errore standard winsorizzato e intervallo di confidenza. Il [test di Brunner–Munzel](brunner-munzel.md) stima la probabilità di superiorità tra due campioni indipendenti con intervallo e dettaglio delle coppie. Il [test di Lepage](lepage.it.md) confronta due campioni sulla posizione e sulla dispersione con una sola statistica congiunta. Il [test di Ansari–Bradley](ansari-bradley.it.md) confronta la scala di due campioni indipendenti, con coda esatta, approssimazione normale o Monte Carlo. Il [test di Anderson–Darling per più campioni](anderson-darling-campioni.it.md) confronta da due a sedici campioni indipendenti con A² di Scholz–Stephens, permutazione esatta o Monte Carlo, confronti a coppie con Holm e una ECDF facoltativa. Il [Cramér–von Mises per due campioni](cramer-von-mises.it.md) confronta due campioni indipendenti con T integrale delle differenze tra le funzioni di ripartizione a destra, coda esatta sulle assegnazioni di indici o Monte Carlo riproducibile, e un grafico a gradini. Il [test delle mediane di Mood](mood-median.md) confronta la mediana di due o più campioni indipendenti in colonne distinte con χ² di Pearson e regola dei pareggi. Il [test esatto dei segni](sign-test.it.md) confronta una colonna, o la differenza Seconda − Prima sulla stessa riga, con una soglia δ: p dalla binomiale esatta senza correzioni, mediana con intervallo da statistiche d’ordine e copertura binomiale, righe scartate con il motivo. La [tendenza di Mann–Kendall](mann-kendall.it.md) valuta una risposta ordinata nel tempo, con τ-b, p esatto o approssimazione normale senza correzione di continuità e pendenza di Sen facoltativa; un p ordinario può non essere valido se la serie è autocorrelata o stagionale. Il [test di Jonckheere–Terpstra](jonckheere-terpstra.it.md) confronta tre o più campioni indipendenti lungo un ordine di gruppi scelto dall’utente, con valore p esatto, approssimazione normale o permutazione Monte Carlo. Il [test di Page per misure ripetute ordinate](page-ordered-repeated.it.md) confronta da tre a dieci condizioni sulla stessa riga, nell’ordine crescente confermato, con coda esatta o approssimazione normale. Il [test di Skillings–Mack](skillings-mack.it.md) confronta da tre a dodici condizioni ripetute anche con blocchi incompleti, con coda chi-quadro, permutazione esatta o Monte Carlo, e non pubblica un p omnibus se il disegno è disconnesso. Il [test di van Elteren](van-elteren.it.md) combina i ranghi di Wilcoxon dentro gli strati con pesi 1/(N+1), senza correzione di continuità. Il [test di Quade](quade.it.md) confronta da tre a dieci condizioni su blocchi completi con ranghi pesati, approssimazione F, coda esatta o Monte Carlo, e lascia vuota F quando il residuo è nullo. Il [kappa di Cohen](cohen-kappa.md) misura la concordanza tra due valutatori con pesi lineari, quadratici o senza pesi, intervallo bootstrap e matrice di concordanza esportabile. Il [kappa di Fleiss](fleiss-kappa.it.md) misura la concordanza nominale di tre o più giudizi per soggetto, da una colonna per valutatore o da conteggi per categoria, con dettaglio per soggetto, grafico e intervallo bootstrap per soggetti facoltativo. L'[alfa di Krippendorff](krippendorff-alpha.it.md) misura l'affidabilità di due o più valutatori anche con giudizi mancanti, con metriche nominale, ordinale, a intervalli, di rapporto e circolare, matrici delle coincidenze, mappa collegata e intervallo bootstrap per soggetti. Il [coefficiente di concordanza di Lin](lin-ccc.it.md) misura quanto due metodi appaiati stanno sulla retta Y = X, con r di Pearson, fattore Cb, spostamenti di scala e posizione, intervallo asintotico (z di Fisher) o bootstrap per coppie e grafico X–Y con la retta di identità. Le [varianze appaiate di Pitman–Morgan](pitman-morgan.it.md) confrontano la variabilità di due misure sulla stessa riga: r di Pearson tra somma e differenza, t su n − 2 gradi di libertà, tre code, e un grafico S–D.

La [permutazione appaiata dei ranghi](friedman-paired-permutations.it.md) è un metodo dei confronti di Friedman, accanto a Dunn: ranghi medi su tutti i livelli del soggetto, coda esatta fino a 18 soggetti informativi o Monte Carlo con seme, Holm sulla famiglia richiesta e W di Kendall in una tabella a parte. La tabella globale di Friedman non cambia.

Test t indipendenti, appaiati e di Welch; test t lognormali per dati positivi, con rapporto fra medie geometriche e intervallo di confidenza ([guida](lognormal-tests-070.md)); test di equivalenza TOST per uno o due campioni, appaiati, Student e Welch, con zona di equivalenza dichiarata dall'utente ([guida](equivalence-tost-071.md)); test di rango; ANOVA ordinaria, di Welch e Brown–Forsythe, con il controllo opzionale di Fligner–Killeen sulla dispersione fra i gruppi ([guida](fligner-killeen.it.md)); misure ripetute, Friedman, Kruskal–Wallis e ANOVA multifattoriale; [Q di Cochran per risposte binarie ripetute](cochran-q.it.md) in tre o più condizioni, con confronti McNemar esatti a coppie corretti con Holm. La [tendenza di Cochran–Armitage](cochran-armitage-exact.it.md) può usare la coda esatta condizionata, con ordine dei livelli confermato e limite di lavoro dichiarato. I [confronti nominali appaiati](paired-nominal.it.md) calcolano Stuart–Maxwell sui margini e Bowker sulla simmetria, per due tempi o due valutatori e da 2 a 32 categorie, a partire da coppie o da una matrice quadrata. Confronti multipli e correzioni, comprese coppie selezionate e controlli del tasso di false scoperte nei flussi supportati.

La [MANOVA](manova.it.md) confronta da due a dieci risposte numeriche insieme tra i livelli di uno o due fattori fissi, con interazione facoltativa e fino a due covariate: test parziale di tipo III per ogni termine con Pillai–Bartlett, Wilks, Hotelling–Lawley e Roy, medie e deviazioni standard per cella, matrici E e H facoltative e righe omesse con il motivo.

I test esatti hanno limiti di calcolo dichiarati; quando è prevista una scelta automatica il risultato indica il metodo usato e l'eventuale motivo dell'approssimazione. I modelli misti REML gestiscono dati mancanti e offrono correzioni Satterthwaite e Kenward–Roger nei disegni supportati.

Sono disponibili normalità e Q–Q, screening di outlier ROUT su modello costante e Grubbs, il [test ESD generalizzato di Rosner](rosner-esd.it.md) per più valori anomali in colonna, tabelle di contingenza e misure diagnostiche. Per le tabelle 2×2 sono disponibili, fra gli altri, intervalli Koopman per il rischio relativo e Baptista–Pike per l'odds ratio. Le [tabelle 2×2 stratificate](stratified-tables.it.md) restano accanto alle tabelle di contingenza e distinte dal confronto delle curve di sopravvivenza: odds ratio di Mantel–Haenszel, coda condizionale esatta o chi-quadrato asintotico, senza correzione di continuità.

Il [test binomiale esatto](exact-binomial.md) confronta due conteggi osservati con una proporzione attesa e riporta i valori p e l’intervallo di Clopper–Pearson.

### Potenza e numerosità da medie e SD

**Analizza → Potenza e numerosità…** pianifica uno studio con t a un campione, t appaiato, t indipendente (con allocazione esatta A:B) o ANOVA a una via bilanciata, partendo dalle medie e dalle SD attese oppure da un effetto standardizzato. Cerca la numerosità minima o calcola la potenza e può disegnare la curva di potenza come grafico nativo. [Conversione, allocazione e assunzioni](power-from-summary.md).

**Strumenti → Potenza per proporzioni appaiate…** (nel catalogo: **Disegno degli studi e simulazione**) calcola la potenza esatta del test di McNemar bilaterale e la prima numerosità di coppie che la raggiunge, anche da un progetto vuoto. Non modifica la potenza per medie e SD. [Disegno, limiti e contratto](mcnemar-power.md).

## Regressioni, curve e calibrazione

- La regressione lineare multipla senza pesi offre il [test di mancato adattamento con repliche](replicate-lack-of-fit.md).
- La regressione lineare multipla senza pesi può essere [confrontata con un secondo modello](ols-model-comparison.md) sullo stesso campione, con AICc, BIC e test F parziale per modelli annidati.
- Regressione lineare, confronto fra rette, Deming, regressioni multiple OLS (anche pesate con pesi fissi gaussiani: 1/|Y|, 1/Y², 1/|Y|^K, 1/SD² o colonna di pesi), logistiche e Poisson con esposizione e diagnostica. [Validazione fuori campione del modello logistico binario](logistic-validation.md): validazione incrociata a K fold stratificata o con colonna di fold, Brier, log loss, AUC ROC, precisione media, matrice di confusione e calibrazione per classi. [Regressione binomiale negativa (NB2)](nb2-regression.md) per conteggi sovradispersi: esposizione, predittori categorici, α stimata per massima verosimiglianza o fissa, IRR con intervalli di Wald e residui di Pearson.
- [Confronto appaiato di due rette Deming](deming-paired.md) nel dialogo Qt. L’opzione parte spenta. Con due serie Y e la stessa X confronta pendenza e intercetta della seconda serie con la prima, sulle righe in cui la stessa unità è misurata in entrambe. I fogli di ogni serie restano quelli di prima.
- [Regressione di Passing–Bablok](passing-bablok.md) nel dialogo Qt, accanto a Deming. Metrica tangente, intervalli analitici, retta di identità facoltativa e limite di lavoro prima di allocare le pendenze. La finestra classica non la propone come comando nuovo.
- [Regressione di Theil–Sen](theil-sen.md) ([English](theil-sen.en.md)) per coppie X, Y con anomalie e X ripetute: pendenza mediana delle coppie con X diverse, intercetta separata o congiunta, intervallo approssimato della sola pendenza con correzione per i pari, diagnostica per riga e grafico dei punti con la retta.
- [Regressione logistica ordinale](ordinal-logit.md) a odds proporzionali con ordine esplicito, soglie e probabilità stimate per profilo; [test di Brant](ordinal-brant.md) dell’ipotesi di odds proporzionali.
- [Regressione logistica multinomiale](multinomial-logit.md) per classi senza ordine: classe di riferimento e livelli scelti, probabilità e previsioni su un altro foglio, grafico delle probabilità. La [validazione](multinomial-validation.it.md) misura accuratezza, log loss e Brier multiclasse fuori campione, con validazione incrociata a K fold (stratificata o con colonna dei fold) oppure su un altro foglio valutato senza ristimare, matrice di confusione e grafico di calibrazione collegato.
- [Regressione logistica di Firth](firth-logit.md) per due esiti con campioni piccoli, eventi rari o separazione. Include stime penalizzate, intervalli e test di profilo o di Wald, previsioni su un altro foglio e il grafico della probabilità.
- [Regressione quantile](quantile-regression.md) ([English](quantile-regression.en.md)) per la mediana o altri quantili della risposta (da 1 a 5 per ricetta): stima esatta con HiGHS, intervalli bootstrap percentili facoltativi con seme, previsioni su un altro foglio e grafico delle rette con la fascia tra i quantili.
- [Regressione ai minimi quadrati parziali (PLS)](pls-regression.md) ([English](pls-regression.en.md)) per predittori numerici correlati o quasi collineari: PLS1 NIPALS con centraggio o standardizzazione, numero di componenti fisso o scelto con validazione incrociata (fold casuali con seme o da una colonna, PRESS, RMSECV, Q²), coefficienti nelle unità del foglio, pesi, carichi o rotazioni, punteggi, previsioni su un altro foglio e grafici collegati osservati/previsti e RMSECV.
- [Regressione ridge](ridge-regression.md) ([English](ridge-regression.en.md)) per una risposta numerica e da 1 a 64 predittori numerici anche collineari: penalità λ sulla somma dei quadrati dei coefficienti, intercetta non penalizzata, predittori standardizzati con la deviazione standard della popolazione o lasciati nelle unità del foglio, λ fisso o scelto con validazione incrociata (fold con seme, RMSE fuori fold, il λ più piccolo a parità), una decomposizione ai valori singolari per fold, coefficienti nelle unità del foglio, fold di ogni riga e grafico RMSE–λ collegato.
- [Regressione logistica binaria ridge](ridge-logit.md) ([English](ridge-logit.en.md)) per una risposta con due esiti e da 1 a 32 predittori numerici anche collineari o con esiti separati: penalità λ/2 sulla somma dei quadrati dei coefficienti, intercetta non penalizzata, metodo di Newton con convergenza controllata, predittori standardizzati con la deviazione standard della popolazione o lasciati nelle unità del foglio, λ fisso o scelto con validazione incrociata stratificata (fold con seme, log-loss media fuori fold, il λ più piccolo a parità), coefficienti nelle unità del foglio, P(evento) anche per le righe di un secondo foglio aggiornate senza rifare la stima e grafico log-loss–λ collegato.
- [Regressione Elastic Net](elastic-net.md) ([English](elastic-net.en.md)) per una risposta numerica e da 1 a 32 predittori numerici: penalità che unisce Lasso e ridge (α da 0 escluso a 1, 1 = Lasso) con coefficienti esattamente a zero, intercetta non penalizzata, discesa per coordinate con condizioni KKT controllate, predittori standardizzati con la deviazione standard della popolazione o lasciati nelle unità del foglio, λ fisso o scelto con validazione incrociata (fold con seme o da una colonna, MSE medio e SE, regola del minimo o di un errore standard senza rifare stime), coefficienti nelle unità del foglio, previsioni su un secondo foglio aggiornate senza rifare la stima e due grafici collegati (percorso dei coefficienti e MSE medio–λ).
- [Regressione logistica binaria Elastic Net](enet-logit.md) ([English](enet-logit.en.md)) per una risposta con due esiti e da 1 a 32 predittori numerici: penalità che unisce lasso e ridge (α da 0 a meno di 1; α = 0 coincide con la logistica ridge, α = 1 non è proposto) sulla somma delle log-loss, intercetta non penalizzata, predittori standardizzati con la deviazione standard della popolazione delle righe di addestramento, Newton prossimale con discesa per coordinate e certificato KKT (1e-9), coefficienti esattamente a zero, coefficienti standardizzati e nelle unità del foglio, λ fisso o scelto con validazione incrociata (fold stratificati con seme o da una colonna, log-loss totale fuori fold / N, il λ più grande a parità), percorso dei coefficienti, diagnostica di convergenza per ogni stima, P(evento) per le righe di un secondo foglio aggiornate senza rifare la stima e grafico log-loss–λ collegato.
- [Regressione robusta di Huber](huber-regression.md) ([English](huber-regression.en.md)) per una risposta numerica e da 1 a 32 predittori numerici: stima M con minimi quadrati ripesati (costante k modificabile, 1,345 proposta; scala = mediana di |residuo| / 0,6745 aggiornata a ogni iterazione, come `rlm` di MASS), peso di ogni riga in tabella e in un grafico collegato, coefficienti nelle unità del foglio con i minimi quadrati a confronto, righe scartate con il motivo, previsioni su un secondo foglio aggiornate senza rifare la stima; senza valori p né intervalli.
- [Regressione hurdle per conteggi](hurdle-count.md) per conteggi con molti zeri: probabilità di un positivo (logit) e conteggio se positivo (Poisson o NB2 troncate a zero, esposizione facoltativa), con odds ratio, rapporti dei tassi, dispersione, calibrazione, previsioni su un altro foglio e il grafico delle masse con la barra > K.
- 118 equazioni a catalogo in 14 famiglie; pesi osservati e IRLS dove supportati, vincoli, diagnostica e bande puntuali.
- [Intervalli dei parametri nei fit non lineari](nonlinear-parameter-intervals.md): Wald a livello configurabile e profili extra-SS asimmetrici nei fit indipendenti, inclusi i pesi osservati e quelli finali congelati IRLS, con stati per ciascun estremo e annullamento.
- [Profili dei parametri per equazioni personalizzate](custom-parameter-profiles.md), con coefficienti fissi, vincoli, SD relative, stati per ogni estremo e annullamento.
- [Profili congiunti delle equazioni globali personalizzate](global-custom-parameter-profiles.md): coefficienti condivisi o locali, vincoli per serie e gradi di libertà dell'intero fit; calcolo annullabile con stati distinti per radici, vincoli e limiti non determinati.
- Fit globali del catalogo con parametri condivisi e vincoli per singola serie; equazioni personalizzate e fit globali personalizzati, con bande puntuali di confidenza o predizione e previsioni per nuove X per serie dal fit congiunto.
- [Equazioni condizionali](conditional-equations-081.md) nei fit personalizzati, singoli e globali: modelli a tratti con `if(...)` e soglie note tenute fisse (i punti di cambio non vengono stimati), colonna del ramo e curve senza tratti fra i rami.
- Confronti fra modelli, AICc, calibrazione diretta e inversa con intervalli nei modelli supportati e [calibrazione razionale Padé (1,1)](pade-calibration.md), spline e LOWESS.
- [Pipeline di operazioni su curve XY](curve-pipeline.md) in Smussa / deriva / integra: differenze prime e seconde ai punti medi, integrale cumulato con trapezi rispetto a una baseline e smussamento Savitzky–Golay combinabile, per blocchi separati dalle righe senza Y; risultati con righe sorgente, unità e note. Più colonne Y condividono la X. Le schede XY per serie si possono collegare ad altre analisi oppure copiare in un foglio modificabile.
- Adattamento robusto di curve (perdita Cauchy, Huber o Soft L1, scala fissa o MAD pilota), con pesi di influenza per punto, confronto facoltativo con il fit ordinario e grafico di curva, residui o pesi; descrittivo, senza errori standard né p ([guida](robust-curve-073.md)).

L'identificabilità, il dominio del modello, i vincoli attivi e il metodo di pesatura possono rendere indisponibile un intervallo anche quando la stima è calcolabile. Le note dei risultati distinguono questi casi.

## Sopravvivenza ed esplorazione multivariata

Kaplan–Meier, tabelle a rischio, [bande simultanee Hall–Wellner](survival-simultaneous-bands.md) (conservative, una per curva), confronti log-rank e Gehan–Breslow–Wilcoxon, Cox con profili e residui, compresi [Schoenfeld scalati e Cox–Snell](cox-fit-diagnostics.md). La [validazione esterna del Cox](cox-validation.it.md) valuta il modello stimato su una seconda coorte di un altro foglio, senza ristimarlo: C di Harrell e di Uno, Brier IPCW a più orizzonti e integrato, calibrazione per gruppi di rischio con grafici collegati e bootstrap percentile facoltativo. Il [Cox condizionale esatto](cox-exact-ties.md) gestisce i pari tempo e riporta coefficienti e modello, fino a 2.000 righe e 8 colonne del modello. L’[analisi dei rischi competitivi](competing-risks.md) include incidenza cumulativa di Aalen–Johansen, intervalli puntuali, stime a tempi scelti, test di Gray omnibus e a coppie con Holm e grafici per una o tutte le cause. La [regressione di Fine–Gray](fine-gray.it.md) modella l’incidenza cumulativa di una causa con predittori numerici e categorici: hazard ratio di sottodistribuzione con errori standard robusti, incidenza prevista per profili a tempi scelti e grafico a gradini collegato. [Regressione Weibull AFT](weibull-aft.md) con censura a destra, forma stimata o fissa, rapporti dei tempi, mediane e curve di sopravvivenza per profilo. [Sopravvivenza media ristretta (RMST)](restricted-mean-survival.md) con confronto di due gruppi a un orizzonte comune, differenza e rapporto tra le aree sotto le curve Kaplan–Meier. La [ROC dipendente dal tempo](time-dependent-roc.it.md) valuta un punteggio di base su dati censurati a più orizzonti (casi entro t, controlli dopo t, pesi IPCW con la Kaplan–Meier della censura), con coordinate ROC, grafico AUC nel tempo collegato e bootstrap percentile facoltativo per soggetti. Sono disponibili curve ROC, DeLong appaiato e [confronti ROC indipendenti](independent-roc-curves.md) con area completa, parziale e parziale standardizzata. La [curva precisione–richiamo](precision-recall.md) valuta punteggi esterni di uno o due strumenti sugli stessi campioni, con precisione media, soglie, prevalenza e bootstrap appaiato stratificato. Bland–Altman include i rapporti geometrici e la variante [per coppie ripetute](bland-altman-repeated.md), con varianza entro e tra soggetti e bootstrap per soggetti.

Il [confronto di AUC dipendenti dal tempo](time-dependent-auc-comparison.it.md) valuta due punteggi sugli stessi soggetti a ogni orizzonte. Riporta le due AUC, la differenza e un intervallo percentile facoltativo con bootstrap appaiato. La differenza e le AUC possono essere mostrate in grafici collegati.

In Kaplan–Meier, **Confronti a coppie** permette di confrontare tutte le coppie, scegliere un controllo o indicare le singole coppie. Con Benjamini–Hochberg, Benjamini–Yekutieli o Benjamini–Krieger–Yekutieli a due stadi, imposta la FDR desiderata in percentuale. Il foglio dei confronti conserva i p grezzi, i p corretti e l’esito di ciascun test. Il riepilogo FDR riporta il numero di test effettivamente usati per ogni risposta. Per il metodo a due stadi i p corretti dipendono dalla soglia scelta.


La [correlazione intraclasse](icc.md) quantifica l’accordo assoluto o la coerenza di più valutatori su misure continue (misura singola o media dei valutatori), con tabella ANOVA, grafico dei profili per soggetto e intervallo bootstrap per soggetti facoltativo, condizionato al pannello di valutatori osservato.

PCA con scree, scores, loadings e biplot, [colori per gruppo, contorni e report facoltativi](pca-reports.md); [analisi fattoriale esplorativa](factor-analysis.it.md) di massima verosimiglianza come `factanal` di R, con Varimax o Promax, analisi parallela con seme, KMO, Bartlett, punteggi di regressione e scree plot collegato; [regressione sulle componenti principali](pca-regression-087.md), [osservazioni supplementari proiettate da un altro foglio](pca-supplementary.md) e ripristino di [ricette PCA compatibili](compatibility.md); [K-means con Lloyd, Hartigan–Wong e MacQueen](kmeans-algorithms.md), con selezione del numero di gruppi e consenso a 17 indici, e [assegnazione di nuove osservazioni da un altro foglio](kmeans-new-observations.md); [stabilità K-means per ricampionamento e semi](kmeans-stability.md), con ARI, Jaccard per gruppo, accordo per osservazione e matrice di co-assegnazione; clustering gerarchico con [ordine ottimale delle foglie](leaf-ordering.md), dendrogrammi, heat map, matrici di correlazione ed [ellissi di confidenza con stili per gruppo](confidence-ellipses.md). Correlazione di Pearson, Spearman o Kendall con risultati dettagliati opzionali; correlazione di più risposte contro un controllo; confronto di due correlazioni di Pearson indipendenti sulla scala z di Fisher ([guida](correlation-details.md)). [Correlazione a misure ripetute](repeated-measures-correlation.md) entro soggetto, con intercette per soggetto, pendenza comune e bootstrap facoltativo per soggetti interi. [Correlazione canonica](canonical-correlation.md) ([English](canonical-correlation.en.md)) tra due insiemi di variabili numeriche, con pesi standardizzati, carichi strutturali e incrociati, ridondanza, punteggi canonici e proiezione di un altro foglio senza nuova stima.

La [correlazione di distanza](distance-correlation.it.md) misura la dipendenza anche non lineare fra due blocchi di variabili numeriche, con dCor classica o dCor² corretta (U-centrata), scala originale o z-score, test di permutazione esatto o Monte Carlo con seme e limiti controllati prima del calcolo.

La [PERMANOVA](permanova.it.md) a un fattore confronta i gruppi su più risposte insieme a partire dalle distanze fra le righe (euclidea, euclidea standardizzata o Bray–Curtis), con pseudo-F, R², p esatto o Monte Carlo con seme e permutazioni facoltative solo dentro i blocchi.

Le [coordinate principali e la PERMDISP](pcoa-permdisp.it.md) dispongono le righe su pochi assi che conservano le distanze (euclidea, euclidea standardizzata o Bray–Curtis con correzione di Lingoes) e verificano se i gruppi sono ugualmente dispersi attorno al proprio centroide o alla mediana spaziale, con ANOVA delle distanze. Il p omnibus viene dalle permutazioni dei residui con seme, oppure da una permutazione condizionale delle distanze dentro blocchi facoltativi (enumerazione completa o Monte Carlo). I confronti a coppie riusano le distanze del fit globale e applicano Holm alle coppie stimabili; due grafici collegati, assi scelti senza ricalcolo e da ogni punto la sua riga del foglio.

[K-medoids (PAM)](kmedoids-pam.it.md) con distanza euclidea o Manhattan sui valori originali: BUILD e SWAP con pareggi risolti sempre nello stesso modo, medoid che sono righe vere del foglio, silhouette per riga e per gruppo, obiettivo passo per passo, righe omesse con il motivo, fino a 4.000 righe complete con limite di memoria e di lavoro controllati prima del calcolo. Due grafici collegati (assegnazioni e silhouette); da ogni punto, barra o riga dei risultati si apre la riga del foglio.

L'[analisi discriminante lineare](lda.md) ([English](lda.en.md)) classifica le righe in 2–20 classi note da 2–32 predittori numerici: covarianza comune, priori empiriche o uniformi, probabilità di ogni classe, classificazione apparente e fuori fold con i gruppi letti da una colonna, matrici di confusione, accuratezza e media dei richiami, nuovi casi di un secondo foglio classificati senza rifare la stima, grafico LD1–LD2 collegato con ritorno alla riga del foglio giusto.

L'[analisi discriminante regolarizzata](rda.md) ([English](rda.en.md)) sta fra la lineare e la [quadratica](qda.md): due parametri, condivisione della covarianza a e contrazione sferica b, fissi o scelti fra 12 combinazioni con la log-loss fuori fold, covarianze effettive di ogni classe, nuovi casi di un secondo foglio senza rifare la stima e grafico collegato delle combinazioni.

La [PERMANOVA fattoriale](permanova-factorial.it.md) porta la PERMANOVA a due fattori fissi incrociati, additivi o con interazione, su distanze euclidee originali o standardizzate: test omnibus, effetti aggiustati o interazione, pseudo-F, R² sul totale, gradi di libertà dal rango del disegno, permutazioni dei residui di Freedman–Lane anche dentro i blocchi, p esatto fino a 100.000 permutazioni o Monte Carlo con seme; celle vuote e fattori confusi vengono segnalati prima del calcolo.
Per ogni k calcolato consulta assegnazioni, centri e metriche e affianca WSS, Silhouette e Gap nel grafico. Una PCA collegata alla tabella delle assegnazioni si aggiorna dopo una modifica della sorgente.

La [meta-analisi](meta-analysis.md) combina differenze o rapporti degli studi con i loro errori standard. Riporta un forest plot modificabile, l’eterogeneità e, su richiesta, l’analisi escludendo uno studio alla volta. Con una colonna di categorie stima un effetto per [sottogruppo](meta-subgroups.md) (effetto comune, tau² condivisa o separata con REML), verifica le differenze con Q_M e disegna un forest plot per sottogruppi. L’[analisi cumulativa](meta-cumulative.md) ripete la sintesi aggiungendo uno studio alla volta nell’ordine scelto, con un foglio dei passi e un grafico collegato. La [meta-regressione](meta-regression.md) stima con REML come l’effetto cambia con moderatori numerici e categoriali, con inferenza di Wald o Knapp–Hartung modificata e un profilo con grafico collegato.
La [silhouette dei cluster](cluster-silhouette-092.md) valuta una partizione già assegnata e riporta risultati per osservazione e per gruppo.


Nel consenso K-means, **Scala di Krzanowski–Lai** usa di default la correzione per il numero di variabili. **WSS senza riscalatura** usa il rapporto assoluto fra due cali consecutivi della somma dei quadrati entro i gruppi. Il foglio dei risultati lo identifica come **WSS-drop ratio** e il rapporto occupa un solo voto nel consenso.

Le [carte di controllo di Shewhart](control-charts.it.md) seguono una misura nel tempo con limiti stimati solo sulla fase di riferimento: I–MR per valori individuali o X̄–R per sottogruppi di 2–10 righe, lacune mantenute nella sequenza, segnali oltre i limiti e regola facoltativa degli otto punti, due carte collegate con lo stesso asse e da ogni punto le righe del foglio.

Lo [studio del sistema di misura (Gage R&R)](gage-rr.it.md) incrociato separa ripetibilità, riproducibilità e variazione tra pezzi con l’ANOVA a due vie, con o senza interazione: componenti esatte, % variazione di studio con k a scelta, % tolleranza se ci sono i limiti, ndc, una griglia che mostra subito la combinazione che rompe il bilanciamento e due grafici collegati da cui si risale alle righe del foglio.

La [capacità di processo](process-capability.it.md) confronta una misura con i limiti di specifica: DS entro i sottogruppi (combinata, N − k gradi di libertà) e complessiva, Cp, Cpk, Cpl, Cpu, Pp, Ppk, Ppl e Ppu, anche con un solo limite, misure osservate fuori specifica senza previsioni dalle code, sottogruppi per chiave anche non contigui e un istogramma collegato con i limiti e le due curve normali; dalle righe scartate o fuori specifica si risale al foglio.

## Controllo delle false scoperte

[Control false discoveries](fdr-control.md) applica BH, BY o BKY a due stadi a più colonne p e famiglie esplicite. Distingue p mancanti e famiglie vuote e offre un grafico diagnostico facoltativo. I p aggiustati BKY dipendono dal livello scelto; quelli BH e BY no.

## Elaborazione dei dati e simulazione

- **Trasforma valori XY.** Scegli un’operazione per X e una per le colonne Y selezionate. Puoi usare coefficienti Y distinti per serie e lavorare sulle singole repliche o sulle loro medie. Sono disponibili logaritmi, esponenziali, funzioni trigonometriche in radianti, logit, probit con offset 5, rango medio a parità di valore e standardizzazione con deviazione standard campionaria. Il rumore gaussiano usa una deviazione standard e un seme salvati nella ricetta. Il risultato si aggiorna quando cambiano i dati sorgente. I risultati fuori dominio restano vuoti e sono contati in **Note**.
- **Formule e incertezze XY.** Scegli **Formula personalizzata** su X o Y. Puoi scrivere espressioni come `=K*Y+X` e usare `IF`. La formula Y riceve la X già trasformata. Una formula X che usa Y produce un blocco di righe per serie, usando la media delle repliche presenti. Nelle tabelle riassuntive, seleziona il centro della serie. Una trasformazione affine riscala SD e SEM e riordina gli estremi se la pendenza è negativa. Puoi anche trasformare gli estremi forniti, oppure ricavarli da SD o SEM e N con l’intervallo t di Student. Interpreta gli estremi trasformati come intervalli di confidenza quando la formula è monotona tra i limiti. Le incertezze non calcolabili restano vuote.

Trasformazioni, normalizzazione, baseline anche con repliche, frazioni del totale, potatura di righe, scambio XY, frequenze, area sotto la curva e picchi. Studi Monte Carlo con seed riproducibile, avanzamento e annullamento.

- [Area sotto la curva per più serie](area-under-curve-uncertainty.md), con picchi per curva e intervallo di confidenza dell’area netta da repliche o medie riassuntive.

## Grafici e figure

Il grafico a mosaico rappresenta le frequenze di due variabili categoriche con tessere di area proporzionale ai conteggi. Puoi colorarle per categoria o per residuo di Pearson e leggere i valori osservati e attesi dal grafico o dalla tabella dei risultati.

Il [grafico alluviale](alluvial-plot.md) rappresenta i flussi di osservazioni su 2 o 3 stadi categorici ordinabili dall’utente (con eventuale colonna di conteggio a interi positivi). Puoi riordinare livelli e stadi, passare tra conteggi e percentuali e risalire direttamente dal percorso alle righe sorgenti nel foglio dati.

Le [intersezioni tra insiemi (vista UpSet)](set-intersections.md) confrontano da 3 a 12 insiemi binari con barre delle cardinalità esatte, matrice delle appartenenze leggibile anche senza colore, dimensioni marginali, limite configurabile (10, 20 o 40) e collegamento diretto alle righe sorgenti nel foglio.

La [mappa di calore a calendario](calendar-heatmap.md) colora i giorni di un intervallo fino a 5 anni civili, con un pannello per anno, una riga per giorno della settimana e i mesi segnati. Il valore del giorno è somma, media o conteggio; lo zero, i giorni senza dati e quelli fuori intervallo restano distinguibili, e da ogni giorno si risale alle sue righe nel foglio.

I [tracciati XY per replica](replicate-traces.md) disegnano una linea per ogni sottocolonna di repliche di un foglio XY, nell'ordine delle righe: una X o una Y mancante o esclusa interrompe il tratto, i punti isolati restano visibili e il foglio *Valori delle repliche* elenca ogni punto con il suo tratto.

Le [densità sovrapposte](ridgeline-plot.md) confrontano le distribuzioni di più campioni con curve impilate su una griglia comune. Puoi riordinare i gruppi, scegliere la larghezza di banda e mostrare le mediane.

Le [coordinate parallele](parallel-coordinates.md) mostrano i profili contemporanei di più variabili. Puoi riordinare e invertire gli assi, passare dalla scala per variabile a quella comune e selezionare un’osservazione per leggere i valori originali. Il [grafico della risposta per soggetto](waterfall-plot.md) ordina valori o variazioni individuali e mostra la posizione di ogni soggetto rispetto alle soglie scelte.

Le [serie XY miste](xy-mixed-series.md) combinano punti, linee, gradini e barre raggruppate sui due assi Y. Formato grafico controlla la larghezza in unità X e l’Ispettore permette di cambiare colore, etichetta e visibilità delle serie supportate. Barre e gradini restano vettoriali nelle esportazioni.

Grafici XY con più serie e due assi Y, barre d'errore anche asimmetriche, Column e Grouped, pile e pile al 100%, punti individuali, box e violini (anche raggruppati per categoria e serie), prima/dopo e traiettorie, forest plot, bubble plot e grafici di composizione.

[Esplora punti](xy-point-explorer.md) confronta le osservazioni delle serie visibili alla stessa X, conserva i duplicati, copia i valori e apre la cella di origine anche da un foglio collegato.

Formattazione di assi, serie, gruppi e legende; Inspector con anteprima, anche per formattare un singolo punto delle serie XY e dei grafici a dispersione ([docs/point-style.md](point-style.md)) e per scrivere accanto ai punti il titolo della riga o il valore di una colonna ([etichette dati](observation-labels.md)); confronti statistici collegati al grafico, parentesi, stelle e lettere nei metodi supportati. Annotazioni e forme native, selezione e disposizione degli oggetti, tratteggi, frecce, riempimenti e colori distinti.

[Tacche aggiuntive, linee e fasce sugli assi](axis-guides.md) supportano assi numerici primari lineari o logaritmici, etichette letterali e anteprima modificabile. Le etichette sul bordo opposto possono sovrapporsi a quelle di un secondo asse Y: la guida descrive il limite.

Gli [assi secondari sincronizzati](linked-axes.md) mostrano la stessa coordinata in un’altra unità (moltiplicatore e scostamento) sul bordo superiore o destro dei grafici XY, di regressione e di sopravvivenza e sull’asse dei valori di Column e Grouped. Seguono spostamento, zoom e inversione dell’asse principale, non cambiano dati né calcoli e restano vettoriali nell’esportazione.

I [riquadri di ingrandimento nei grafici XY](plot-insets.md) ([English](plot-insets.en.md)) mostrano fino a 4 zone ingrandite su grafici XY nativi a pannello singolo con evidenziazione sorgente, connettori facoltativi, legenda indipendente opzionale ed export vettoriale SVG e PDF.

Layout fino a 12 pannelli; export PNG, TIFF, SVG, PDF e PDF multipagina. Le porzioni vettoriali compatibili restano vettoriali negli export nativi; una heat map rasterizzata o una vista importata non diventa automaticamente un disegno nativo.

Il pannello **Oggetti del layout** nel menu Visualizza mostra l'ordine degli oggetti e permette di selezionare anche quelli coperti. Si possono spostare oggetti e gruppi di un livello, portarli davanti o dietro, bloccarli e aprire il grafico di origine.

## Interoperabilità e verifiche

I [grafici a dispersione importati compatibili](release-088.md) conservano coordinate modificabili, colori per categoria e assi lineari.

L’importazione dei formati legacy è parziale e dipende dalla struttura del documento: vedi [formati e limiti](compatibility.md). L'[archivio delle versioni](release-history.md) conserva i dettagli storici; la [documentazione tecnica](coverage.md) approfondisce metodi e scelte numeriche.

La 0.80.0 beta è stata verificata con 2.421 test sia su Linux sia su Windows, con gli smoke GUI completi e con il portabile nativo. [Collaudi e limiti](validation-080.md). Il dialogo TOST è stato collaudato a 1024×768 e 1920×1200 reali. Questa evidenza riguarda i casi provati e non equivale a una validazione per qualsiasi impiego. Vedi [validazione e responsabilità](legal.md) e [rapporto TOST](validation-tost-086.md).

La regressione lineare offre anche [stime di Y a X fissata e intervalli inversi di X a Y fissata](linear-point-estimates.md), compresi gli intervalli asimmetrici dell’intercetta X.

Il [rapporto 0.71](validation-071.md) conserva i precedenti collaudi della UI, inclusa la scalatura Windows 125/150%; tali prove non sono state ripetute per il nuovo dialogo TOST.

Spearman dettagliato e contro controllo: test esatti con legami fino a 17 coppie complete, entro limiti espliciti di lavoro e memoria, con annullamento e compatibilità delle ricette precedenti. Vedi [guida](spearman-exact-extended.md).

Normalità e lognormalità con quattro test, pannelli Q–Q affiancati e confronto dei due modelli mediante verosimiglianze, AIC e pesi relativi. Vedi [guida](lognormality.md).

### Medie marginali stimate

Sempre nelle opzioni dell’ANOVA multifattoriale di Tipo III, l’[inferenza robusta HC3](anova-hc3.it.md) aggiunge test di Wald per termine e contrasti pianificati con errori standard robusti all’eteroschedasticità, dallo stesso fit e senza toccare la tabella classica.

Nelle opzioni dell’ANOVA multifattoriale, attiva le [medie marginali stimate](anova-marginal-means.md) per ottenere una scheda con stima, errore standard, gradi di libertà residui e intervallo di confidenza. Ogni combinazione della griglia di riferimento ha lo stesso peso.

Le opzioni di [visualizzazione dei risultati](release-111.md) impostano cifre significative e formato dei valori p per l’ANOVA multifattoriale, il test t, la regressione non lineare e Kaplan–Meier. Le impostazioni si salvano con la ricetta e si applicano alle tabelle a schermo e in stampa.

### ANOVA da statistiche riassuntive

**Group Comparison → One-way ANOVA from summaries** confronta gruppi indipendenti
partendo da media, SD/SEM/CV (%) e numerosità, anche in sottocolonne di un foglio
Grouped. Offre ANOVA ordinaria e confronti Tukey–Kramer, Holm o Bonferroni,
con grafico delle medie e intervalli basati sulla varianza aggregata.
[Istruzioni e limiti](summary-anova.md).

**Group Comparison → Two-way ANOVA from summaries** fa l’ANOVA ordinaria di due
fattori fissi incrociati partendo da media, SD o SEM e numerosità di ogni cella.
Accetta le sottocolonne di un foglio Grouped e, in alternativa, le colonne lunghe
dei due fattori. Il modello è il disegno completo con interazione e somme dei
quadrati di tipo III. Nel caso bilanciato (medie 2, 6, 4 e 12, SD 1, N 3) gli F
sono 48, 108 e 12, con somma dei quadrati residua 8. Nel caso sbilanciato il
livello `Dose $` resta letterale. Le medie marginali a peso uguale sono stime dei
contrasti, non la scheda delle medie marginali stimate.
[Istruzioni e limiti](summary-twoway-anova.md).

### Test t da misure individuali

**Group Comparison → t-test** accetta una colonna di misura con un gruppo oppure
due colonne di misura separate. Per il disegno appaiato si seleziona il soggetto
e si usano le coppie complete. Welch e Student escludono i mancanti per campione.
Il livello di confidenza si applica al foglio e al grafico di stima. L'alternativa
direzionale cambia il p del test, e l'intervallo resta bilaterale. I dettagli
del test appaiato includono g di Hedges e il test di Pearson per correlazione
positiva tra le misure appaiate.

### Test t da statistiche riassuntive

**Group Comparison → Unpaired t-test from summaries** confronta due gruppi
indipendenti usando media aritmetica, SD/SEM/CV (%) e numerosità. Offre Welch
e Student, differenza ipotizzata, intervallo bilaterale e grafico della
differenza, senza ricostruire osservazioni individuali.
[Istruzioni e limiti](summary-ttest.md).


Con [Trova nel progetto](project-search.md) puoi cercare nei dati, nei risultati disponibili e nei fogli Info, quindi aprire la posizione trovata.

Le [fasce continue per gli intervalli Y](xy-error-bands.md) mostrano l’incertezza delle serie XY con tratti interrotti in corrispondenza dei dati mancanti o esclusi.
