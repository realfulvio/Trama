# Regressione ridge

**Analizza → Regressione ridge…** (inglese: Analyze → Ridge regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, dopo la regressione PLS) stima una risposta numerica da uno o più predittori numerici anche quando sono **collineari**, dove la regressione multipla dà coefficienti instabili o non si stima affatto. Una penalità λ sulla somma dei quadrati dei coefficienti li tiene piccoli; λ si fissa a mano oppure si sceglie con la validazione incrociata.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Regressione-ridge.alab`.

## Il modello

Con i predittori sulla scala scelta, z = (x − media) / scala, i coefficienti minimizzano

    Σ (y − intercetta − z b)² + λ Σ bⱼ²

L'**intercetta c'è sempre e non è penalizzata**. Trama calcola la soluzione da una decomposizione ai valori singolari dei predittori centrati, z = U diag(s) V':

    b = V diag(s / (s² + λ)) U' (y − ȳ)

che resta stabile anche con predittori perfettamente collineari (un valore singolare nullo non aggiunge niente). Poi riporta tutto alle unità del foglio: **coefficiente = b / scala**, **intercetta = ȳ − Σ media × coefficiente**, e **valore stimato = intercetta + Σ coefficiente × predittore**.

- **Risposta** numerica e da **1 a 64 predittori** numerici distinti, nell'ordine in cui li spunti (è l'ordine delle tabelle). La risposta non può essere anche un predittore.
- **Standardizza predittori** (spuntato nelle ricette nuove): ogni predittore è centrato e diviso per la sua **deviazione standard della popolazione** (divisore n) calcolata sulle righe da cui il modello impara. Così λ pesa allo stesso modo predittori misurati su scale diverse. Senza standardizzazione i predittori sono solo centrati e λ penalizza i coefficienti nelle unità del foglio.
- **Gradi di libertà effettivi** = Σ s² / (s² + λ): vanno da 0 (λ molto grande) al numero di predittori non collineari (λ → 0).
- Con λ → 0 e predittori di rango pieno la ridge coincide con i minimi quadrati ordinari.

**Controlli.** Prima di calcolare, Trama rifiuta indicando il campo e la pagina del dialogo: λ non finito, zero o negativo, liste con valori ripetuti o fuori dai limiti, fold o seme non interi, la risposta usata anche come predittore. Dai dati rifiuta: meno di 2 righe complete, un predittore costante nelle righe usate (con il suo nome), numeri così grandi che i loro quadrati non sono più finiti. I predittori collineari che variano sono ammessi.

## Come scegliere λ

*Scelta di lambda* ha due modi.

- **λ fisso**: il modello usa il valore scritto in *Lambda* (per esempio `2,5` o `1e-3`; il punto decimale è accettato).
- **Scegli λ con validazione incrociata** (predefinito): si prova ogni valore della lista *Valori di lambda* (da 2 a 32 valori distinti maggiori di zero, separati da punto e virgola; predefinito 0,01; 0,1; 1; 10; 100; 1000) **sugli stessi fold**.

I fold si formano così: le righe complete, nell'ordine del foglio, sono permutate con `random.Random(seme).shuffle` di Python e la posizione *i* della permutazione va nel fold (*i* mod K) + 1, dove K è il numero di fold (da 2 a 10, predefinito 5; seme predefinito 20261213). **Stessi dati e stesso seme danno gli stessi fold**, anche dopo aver salvato e riaperto il progetto.

In ogni fold centri e scale si calcolano dalle **sole righe di addestramento** e si applicano alle righe lasciate fuori. Poi

    MSE = Σ (y − ŷ fuori fold)² / N,   RMSE = √MSE

sommando gli errori fuori fold di **tutte** le N righe complete. Si sceglie l'**RMSE minimo**; valori entro 1e-12 relativo dal minimo contano come uguali e vince il **λ più piccolo**. Il modello finale si stima con il λ scelto su tutte le righe complete.

**Attenzione:** questa validazione incrociata serve a **scegliere λ**. Il suo RMSE è misurato dopo aver fatto la scelta sugli stessi dati, quindi non è una validazione esterna del modello finale.

Ogni blocco di addestramento deve avere almeno 2 righe, altrimenti Trama chiede meno fold. Se un predittore è costante nelle righe di addestramento di un fold (succede quando varia solo nelle righe lasciate fuori) e i predittori sono standardizzati, in quel fold il suo contributo è zero; il riepilogo lo nomina alla voce *Costante in un blocco di addestramento*, per esempio `X3 (fold 2)`.

Il calcolo fa **una sola decomposizione per fold** più una per il modello finale, qualunque sia il numero di valori di λ: con 5 fold sono 6 decomposizioni, riportate nel riepilogo.

## Il dialogo

Due pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni casella. Il dialogo sta in 1024×768.

1. **Dati.** *Risposta*, l'elenco dei *Predittori* (spunta, e Su/Giù per l'ordine), *Etichette di riga* (copiate nelle tabelle per riga, non entrano nel modello). Sotto l'elenco si leggono la risposta, i predittori e le righe complete.
2. **Modello.** *Standardizza predittori*, *Scelta di lambda*, *Lambda* (solo con λ fisso), *Valori di lambda*, *Fold*, *Seme* e *Grafico collegato* (solo con la validazione incrociata).

Un errore riporta il dialogo sulla pagina e sul campo giusti, senza avviare alcun calcolo.

## Righe usate, escluse e incomplete

Contano la risposta e i predittori scelti. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, ha un **valore non valido** se una cella contiene un testo o un numero non finito (con il valore nel motivo), è **incompleta** se manca un valore, **usata** altrimenti. Le righe non usate restano in *Previsioni e residui* con stato e motivo e non entrano nei fold.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo** | risposta, predittori, standardizzazione e scala, centro della risposta, scelta di λ, λ usato, valori provati, fold, seme, RMSE della validazione incrociata, predittori costanti in un fold, righe usate / incomplete / con valori non validi / escluse, R² e RMSE di addestramento, gradi di libertà effettivi, decomposizioni |
| **Coefficienti** | intercetta e un coefficiente per predittore nelle unità del foglio, il coefficiente penalizzato (sulla scala su cui agisce λ), centro e scala di ogni predittore |
| **Previsioni e residui** | una riga per ogni riga del foglio: riga di origine, etichetta, stato, fold, osservato, stimato, residuo, previsione e residuo fuori fold del λ scelto, motivo |
| **Confronto λ** | per ogni λ provato: MSE, RMSE, gradi di libertà effettivi e stato (*Scelto* o *Candidato*) |
| **Fold delle osservazioni** | il fold di ogni riga completa e la sua previsione fuori fold per ogni λ provato |
| **Note** | formula, scala, decomposizione, regola dei fold, regola di scelta, limiti |

*Confronto λ* e *Fold delle osservazioni* ci sono solo con la validazione incrociata. A schermo, negli appunti e nei file ci sono **tutte le cifre** dei risultati.

Non sono riportati valori p né intervalli dei coefficienti: le formule dei minimi quadrati ordinari non valgono per una stima penalizzata. Predittori categoriali, pesi e validazione incrociata a gruppi non sono previsti.

## Grafico collegato

Con *Grafico collegato* spuntato (solo con la validazione incrociata, una volta, al momento della creazione) Trama aggiunge il grafico **RMSE–λ**: l'RMSE di ogni λ provato su asse X logaritmico, con il λ scelto cerchiato e il suo valore in legenda con tutte le cifre. Il grafico legge il foglio *Confronto λ*: cambiarne titolo, stile o esportarlo **non rifà mai la stima**.

## Quando si ricalcola

| Cambia | Effetto |
| --- | --- |
| una cella o un'esclusione nella risposta o in un predittore | il modello è stimato di nuovo **una volta** |
| la ricetta (λ, lista, fold, seme, scala, predittori) | il modello è stimato di nuovo **una volta** |
| Annulla / Ripeti | tornano i risultati di prima senza rifare stime già fatte |
| grafico (titolo, stile, esportazione) | nessuna nuova stima |

Il calcolo si può **annullare**: si ferma tra un fold e l'altro, non scrive la ricetta e non lascia risultati parziali.

## Prestazioni

50.000 righe × 8 predittori standardizzati, 12 valori di λ su 5 fold: circa 0,24 s, 27 MiB di picco e 6 decomposizioni su un processore x86-64 a 4 core (`python tests/bench_ridge.py`). Con una decomposizione per λ e per fold (60) lo stesso passo richiede circa 0,79 s. L'annullamento risponde in meno di 70 ms.

## Confronto con altri programmi

Sui casi di `tests/data/ridge_regression/` i coefficienti (con λ fisso e del modello finale) e l'RMSE di ogni λ provato coincidono con R 4.3.3. Con i predittori standardizzati il riferimento è `MASS::lm.ridge` 7.3-60, che scala con la deviazione standard della popolazione come Trama: differenza relativa massima 2,2e-14 (il test accetta 1e-11). Senza standardizzazione il riferimento sono le equazioni normali (X'X + λI)⁻¹X'y: 4e-15 sui dati collineari del pacchetto e 6,8e-12 su un caso quasi collineare, dove a perdere cifre sono le equazioni normali (il test accetta 1e-9). Il λ scelto dalla validazione incrociata sugli stessi fold è lo stesso. In ogni fold i coefficienti standardizzati coincidono con scikit-learn `Ridge` entro 1e-11. Lo script R è `tests/data/ridge_regression/oracolo.R`; Trama non dipende né da R né da scikit-learn.
