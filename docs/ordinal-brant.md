# Test di Brant per la regressione logistica ordinale

La [regressione logistica ordinale](ordinal-logit.md) presuppone **odds proporzionali**: un solo coefficiente per predittore, uguale a ogni soglia. Il test di Brant verifica questa ipotesi. È un’opzione della stessa analisi, spenta per le ricette nuove e per tutte quelle salvate prima. Versione inglese: [Brant test](ordinal-brant.en.md).

## Come attivarlo

1. **Analizza → Regressione e curve → Regressione logistica ordinale**, oppure **Cambia parametri** su un’analisi esistente.
2. Nella pagina **Opzioni** spunta **Test di Brant**.
3. Premi Esegui analisi.

Il test usa esattamente le righe, l’ordine delle categorie, la codifica a variabili indicatrici e i livelli di riferimento del modello ordinale. Attivarlo aggiunge tre fogli dopo gli altri e non cambia coefficienti, soglie, probabilità stimate o profili. Se cambi solo i profili o *Mostra grafico*, né il modello ordinale né il test vengono ricalcolati.

## Che cosa calcola

Con *J* categorie ordinate il test stima *J* − 1 regressioni logistiche binarie separate e non penalizzate, una per soglia: *Y* sopra la categoria *j* contro *Y* fino alla categoria *j*. Ognuna ha un’intercetta e le stesse colonne dei predittori del modello ordinale. Se le odds sono proporzionali, le pendenze di queste regressioni stimano lo stesso coefficiente a ogni soglia.

La statistica di Wald confronta le pendenze delle soglie 2 … *J* − 1 con quelle della soglia 1:

```text
χ² = δ' [C V C']⁻¹ δ        δ = (b₂ − b₁, …, b_(J−1) − b₁)        gl = (J − 2) · q
```

*q* è il numero di colonne di pendenza e *V* la covarianza congiunta delle pendenze binarie (Brant, 1990). Indicando con p̂ⱼ le probabilità stimate della regressione *j* e con Aⱼ = W′ diag(p̂ⱼ(1 − p̂ⱼ)) W, il blocco (*j*, *l*) con *j* ≤ *l* è Aⱼ⁻¹ [W′ diag(p̂ₗ(1 − p̂ⱼ)) W] Aₗ⁻¹; il blocco (*l*, *j*) è il suo trasposto. I prodotti pesati si calcolano senza matrici N × N.

Il test di un predittore usa solo le sue colonne, con gl = (*J* − 2) per colonna. Un predittore categorico si verifica congiuntamente, con tutte le sue variabili indicatrici, quindi il risultato non dipende dal livello di riferimento. Invertire l’ordine delle categorie cambia il segno delle pendenze e le etichette delle soglie, non χ² né p.

Due avvertenze:

* le regressioni binarie sono stime di massima verosimiglianza separate e la statistica si confronta con una χ²: il p è un’approssimazione che richiede abbastanza soggetti da entrambe le parti di ogni soglia;
* le probabilità binarie stimate possono incrociarsi fra una soglia e l’altra. Trama mantiene il calcolo classico e non le riordina né le tronca.

## Risultati

1. **Test di Brant**: una riga per predittore e un’ultima riga *Globale*, con Chi quadrato, gl, p e Nota.
2. **Brant: regressioni binarie**: per ogni soglia (`Stage > Low`, `Stage > Medium`, …) l’intercetta e le pendenze con Stima ed ES nelle unità del foglio, e i conteggi dei due esiti, *N sopra* e *N fino alla soglia*.
3. **Brant: diagnostica**: per ogni soglia Stato, iterazioni di Newton, N e *Righe incomplete*; l’ultima riga *Globale* riporta lo stato dell’intero test.

Ogni numero mostra tutte le cifre a schermo, nella copia e nell’esportazione CSV. Le intestazioni e i nomi dei fogli esportati restano in inglese, come nel resto delle analisi.

## Quando il test non si può calcolare

Il modello ordinale e i suoi fogli restano come sono. I fogli di Brant vengono scritti comunque, con Chi quadrato e p vuoti, e la Nota indica la causa:

| Stato | Significato |
|---|---|
| Separazione | Un predittore ordina (quasi) perfettamente i due esiti di una soglia, quindi le pendenze binarie non sono finite. Quella soglia resta senza stime. |
| Non convergente | La regressione binaria di una soglia non converge in 100 iterazioni di Newton. |
| Informazione singolare | L’informazione di una regressione binaria non è invertibile. |
| Covarianza non utilizzabile | La covarianza delle differenze fra le pendenze non è definita positiva. |
| Non applicabile | Meno di 3 categorie o nessun predittore. L’analisi ordinale rifiuta già entrambi i casi, quindi compare solo in ricette costruite fuori dal dialogo. |

## Esempio

`tests/data/ordinal_brant/dati/non-proporzionale.csv` ha 200 righe: *Stage* (Low, Medium, High) e *Treatment* (0 o 1). Scegli Risposta *Stage*, Predittori *Treatment*, ordine *Low, Medium, High* e spunta **Test di Brant**.

| Soglia | Pendenza di Treatment |
|---|---|
| Stage > Low | 1.7917594692278476 (log 6) |
| Stage > Medium | 2.5818989157741274 |

χ² = 7.089697436526224 con 1 gl, p = 0.007752833502677076: l’effetto del trattamento è nettamente più forte alla soglia superiore. Con l’ordine *High, Medium, Low* le pendenze diventano −2.581898915774128 e −1.7917594692278467 e χ² resta lo stesso. In `proporzionale.csv` l’odds ratio è 2 a entrambe le soglie e χ² è 0 a meno degli arrotondamenti (p = 1).

## Verifica

* `tests/data/ordinal_brant/oracolo.R` ricalcola ogni caso con `glm.fit` di R e la covarianza incrociata scritta per esteso; `verifica.py` confronta Trama con l’oracolo entro 10⁻⁷ in assoluto o 10⁻⁶ in relativo. `adattatore.py motore` legge i risultati del motore, `adattatore.py finestra CARTELLA` i CSV esportati dalla finestra durante lo smoke.
* `brant-pacchetto.R` ripete il test con `brant::brant(by.var = TRUE)` su `MASS::polr`. Quel pacchetto stima le regressioni binarie con la tolleranza predefinita di glm, quindi concorda fino a circa tre cifre significative.

## Costo

Su uno Xeon a 4 core da 2,1 GHz (Linux), con 50.000 righe, 5 categorie e 4 predittori (uno categorico a 3 livelli), il modello ordinale richiede circa 2,5 s e il test di Brant 0,1 s in più, con un picco di circa 7 MiB di memoria tracciata. Annulla ferma le regressioni binarie entro un’iterazione. L’analisi ordinale legge fino a 40.000 righe complete; il benchmark alza il limite solo per il proprio processo (`tests/data/ordinal_brant/benchmark.py`).

## Riferimento

Brant R. *Assessing proportionality in the proportional odds model for ordinal logistic regression.* Biometrics 1990; 46: 1171–1178. [PubMed](https://pubmed.ncbi.nlm.nih.gov/2085632/)
