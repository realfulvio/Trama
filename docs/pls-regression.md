# Regressione ai minimi quadrati parziali (PLS)

**Analizza → Regressione ai minimi quadrati parziali (PLS)…** (inglese: Analyze → Partial least squares regression (PLS)…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, dopo la regressione quantile) stima una risposta numerica da molti predittori numerici **correlati o quasi collineari**, dove la regressione multipla diventa instabile. Il modello riassume i predittori in poche **componenti** costruite per spiegare la risposta e poi riporta tutto a coefficienti nelle unità del foglio.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e i grafici in PNG, SVG e PDF. Esempio pronto: `docs/examples/Regressione-PLS.alab`.

## Il modello

Trama stima una **PLS1** (una sola risposta) con l'algoritmo **NIPALS** e deflazione di X e di y. Per la componente *a*, sui dati residui X_a e y_a:

    w = X_a'y_a / ‖X_a'y_a‖,   t = X_a w,   p = X_a't / t't,   q = y_a't / t't
    X_(a+1) = X_a − t p',      y_(a+1) = y_a − t q

Con *k* componenti i coefficienti sui dati preparati sono b = W (P'W)⁻¹ q; Trama li riporta alle unità del foglio, con **valore stimato = intercetta + Σ coefficiente × predittore**.

- **Risposta** numerica e da **2 a 200 predittori** numerici, nell'ordine in cui li spunti (è l'ordine delle tabelle).
- **Scala**: X e y sono **sempre centrati** sulle righe da cui il modello impara. *Standardizza* (predefinito) divide anche ogni colonna per la deviazione standard campionaria (n − 1), così un predittore su una scala grande non prevale; *Solo centraggio* lascia le unità.
- **Segno** delle componenti: il peso X di valore assoluto massimo è positivo (a parità, il primo predittore). Pesi, carichi e punteggi di una componente cambiano segno insieme; coefficienti e previsioni non ne dipendono.
- Con tante componenti quanti sono i predittori (e predittori di rango pieno) la PLS coincide con i minimi quadrati ordinari.

**Controlli.** Trama rifiuta, nominando il campo e la colonna: risposta costante, predittore costante, celle non numeriche (con riga e valore), più componenti del **rango numerico** dei predittori (con il nome del predittore che è combinazione lineare degli altri, da una QR con pivot), una **componente degenere** (la risposta residua è ortogonale ai predittori residui: non aggiunge nulla), numeri non finiti. Le componenti non vengono mai tolte in silenzio.

## Quante componenti

*Scelta delle componenti* ha due modi.

- **Numero fisso**: il modello usa esattamente quel numero (da 1 al rango).
- **Scegli con validazione incrociata** (predefinito): si provano tutti i numeri da 1 al *Numero massimo provato*, **sugli stessi fold**. In ogni fold centri, scale e componenti si ricalcolano dalle sole righe di addestramento e si prevedono le righe lasciate fuori. Poi

      PRESS = Σ (y − ŷ fuori fold)²,   RMSECV = √(PRESS / N),   Q² = 1 − PRESS / PRESS0

  dove PRESS0 prevede ogni riga lasciata fuori con la media della risposta nelle righe di addestramento del suo fold. Si sceglie l'**RMSECV minimo**; valori entro 1e-10 relativo contano come uguali e vince il numero di componenti più piccolo. Il modello finale è stimato su **tutte** le righe usate con il *k* scelto.

  **Attenzione:** RMSECV e Q² servono a **scegliere k**, non sono una validazione esterna del modello.

I fold:

- **Casuale con seme** (predefinito 5 fold, seme 20261210): le righe usate sono permutate con il seme e la posizione *i* della permutazione va nel fold (*i* mod K) + 1. Stessi dati e stesso seme danno gli stessi fold.
- **Da una colonna**: ogni valore distinto di una colonna del foglio è un fold (numeri in ordine numerico, poi testi). Una riga senza fold è *incompleta* e resta fuori dal modello. La colonna dei fold non può essere la risposta né un predittore.

Prima di stimare, Trama controlla che il massimo non superi il rango e che ogni fold lasci abbastanza righe di addestramento (almeno k + 1). Un fold in cui un predittore o la risposta sono costanti nelle righe di addestramento è rifiutato con il nome del predittore e del fold. Un numero di componenti che in qualche fold dà una componente degenere è *Non stimabile*, ha il motivo nella tabella e non partecipa alla scelta.

Il calcolo estrae **una sola volta per fold** le componenti fino al massimo e ottiene i modelli da 1 a K come prefissi dello stesso NIPALS.

## Il dialogo

Tre pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni casella. Il dialogo sta in 1024×768.

1. **Dati.** *Risposta*, l'elenco dei *Predittori* (spunta e frecce Su/Giù per l'ordine; scegliere una colonna come risposta la toglie dai predittori), *Etichette di riga* (copiate nelle tabelle per riga, non entrano nel modello).
2. **Modello.** *Scala*, *Scelta delle componenti*, *Componenti* (con la validazione incrociata diventa *Numero massimo provato*), *Assegnazione dei fold*, *Fold* e *Seme* oppure *Colonna dei fold*, *Carichi mostrati*, *Punteggi*, *Grafici collegati*.
3. **Previsione.** Il *Foglio da prevedere* e, per ogni predittore, la colonna di quel foglio da cui leggerlo (sono proposte le colonne con lo stesso nome), *Etichette di riga della previsione*.

Un errore riporta il dialogo sulla pagina e sul campo giusti; i controlli della ricetta si fanno prima di avviare qualsiasi calcolo.

## Righe usate, escluse e incomplete

Contano la risposta, i predittori scelti e, con la colonna dei fold, quella colonna. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, **incompleta** se manca un valore, **usata** altrimenti. Le righe non usate restano nelle tabelle per riga con stato e motivo.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo dei dati** | risposta, predittori, scala, scelta, componenti del modello finale, fold, righe usate / incomplete / escluse, R² di addestramento, RMSECV e Q² del *k* scelto |
| **Validazione incrociata** | per ogni numero di componenti: PRESS, RMSECV, Q², stato (*Scelto*, *Candidato*, *Non stimabile*) e motivo |
| **Coefficienti** | intercetta e un coefficiente per predittore nelle unità del foglio, più il coefficiente standardizzato (coefficiente × DS del predittore / DS della risposta) |
| **Varianza spiegata** | per componente, percentuale e cumulata della varianza di X e di y |
| **Pesi X**, **Carichi X** o **Rotazioni X** | secondo *Carichi mostrati*: W, P o W* = W (P'W)⁻¹ (i punteggi sono T = X W*); l'ultima riga è il carico Y q |
| **Centri e scale** | media e scala usate per ogni colonna |
| **Valori stimati** | una riga per ogni riga del foglio: riga, etichetta, stato, fold, osservato, stimato, residuo, previsione e residuo fuori fold del *k* scelto, motivo |
| **Previsioni fuori fold** | la previsione fuori fold di ogni numero di componenti provato |
| **Punteggi** | i punteggi T1… del modello finale (se *Punteggi* è spuntato) |
| **Previsioni**, **Colonne della previsione** | con un foglio da prevedere, vedi sotto |
| **Note** | segno, scala, fold, formule, regola di scelta |

A schermo, negli appunti e nei file ci sono **tutte le cifre** dei risultati.

## Grafici collegati

Con *Grafici collegati* spuntato (una volta, al momento della creazione) Trama aggiunge:

- **Osservati e previsti**: valori stimati del modello finale e, con la validazione incrociata, le previsioni fuori fold del *k* scelto, con la bisettrice.
- **RMSECV** (solo con la validazione incrociata): RMSECV per numero di componenti, con il *k* scelto cerchiato e il valore in legenda.

I grafici leggono i fogli dei risultati: cambiarne titolo, stile o esportarli **non rifà mai la stima**.

## Applicare il modello a un altro foglio

**Previsioni** ha una riga per ogni riga del foglio scelto, nell'ordine del foglio, con lo stato: *Prevista*, *Valore mancante* (con le colonne che mancano), *Valore non valido* o *Esclusa*, e il motivo. **Colonne della previsione** ricorda quale colonna ha fatto da quale predittore. Le previsioni usano centri, scale e coefficienti del fit: non si stima nulla di nuovo.

| Cambia | Effetto |
| --- | --- |
| una cella del **foglio da prevedere** | si rifanno solo le previsioni: **nessuna nuova stima** |
| *Carichi mostrati*, *Punteggi*, le colonne della previsione | nessuna nuova stima |
| una cella, un'esclusione o una riga del foglio di **stima** | il modello è stimato di nuovo **una volta** |
| Annulla / Ripeti | tornano i risultati di prima senza rifare stime già fatte |
| grafici (titolo, stile, esportazione) | nessuna nuova stima |

Il calcolo si può **annullare** tra un fold e l'altro e tra una componente e l'altra: resta l'ultimo risultato completo, mai uno parziale.

## Prestazioni

50.000 righe × 8 predittori, validazione incrociata da 1 a 6 componenti su 5 fold e 50.000 righe da prevedere: circa 0,26 s e 54 MiB di picco su un processore x86-64 a 4 core (`python tests/bench_pls.py`). L'annullamento risponde in meno di 20 ms.

## Confronto con altri programmi

Sul caso del pacchetto (`tests/data/pls_regression/`) coefficienti, valori stimati, previsioni fuori fold, PRESS, RMSECV, *k* scelto e previsioni coincidono con il pacchetto R **pls** 2.8 (`plsr`, metodo `oscorespls`, stessi segmenti) entro 1e-10 relativo, per entrambe le scale; pesi, carichi, rotazioni e punteggi coincidono con scikit-learn `PLSRegression` (stessi segni) entro 1e-12. Lo script R è `tests/data/pls_regression/oracolo.R`; Trama non dipende né da R né da scikit-learn.
