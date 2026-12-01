# Regressione di Cox stratificata

[Test dei rischi proporzionali](cox-ph-test.md) · [Presentazione](../README.md)

In **Analyze → Survival Analysis → Cox regression** (in italiano **Analisi → Analisi di sopravvivenza → Regressione di Cox**) la pagina **Variables** (**Variabili**) ha il campo facoltativo **Strata** (**Strati**), accanto a **Time**, **Event** e ai predittori. Il valore iniziale è **(none)** (**(nessuna)**): le ricette esistenti producono gli stessi fogli di prima, bit per bit.

Con una colonna scelta il modello stima **un solo vettore di coefficienti** e **una funzione di rischio di base per ogni strato**. Nessun coefficiente è stimato per i livelli dello strato.

## Opzioni

| Chiave canonica | Italiano | Valore iniziale |
| --- | --- | --- |
| `Strata` | Strati | nessuna (`null`) |

Una sola colonna, di testo o numerica trattata come etichetta. Può avere al più 100 livelli fra le righe complete. Non può essere anche **Time**, **Event** o un predittore: l'errore compare sul campo **Strata**, che prende il focus, con il ruolo in conflitto nel messaggio. Con i pari merito **Exact (conditional)** il campo è rifiutato allo stesso modo e **Ties** resta quello scelto.

## Calcolo

La verosimiglianza parziale, lo score e l'informazione sono **sommati fra gli strati** a coefficienti comuni. In ogni strato gli insiemi a rischio e i **pari tempo** (Breslow o Efron) sono quelli dello strato: lo stesso istante in due strati sono due insiemi a rischio distinti. L'adattamento passa una sola volta; il test dei rischi proporzionali e gli altri fogli riusano la stessa stima.

- **Stesse righe per tutti i risultati.** Una riga con cella vuota in tempo, evento, predittori o strato è fuori da tutto. `Incomplete rows` la conta, e i gradi di libertà dei fattori seguono i livelli rimasti dopo il filtro.
- **Foglio `Strata`.** Per ogni livello: `N`, `Events` e `Status`. Uno strato **senza eventi** compare con lo stato «No events: no baseline hazard, no contribution»: non contribuisce alla stima e non ha curva di base.
- **Rischio di base per strato.** `Baseline survival` ha una colonna `Stratum` e i salti di Breslow dello strato, calcolati a X = 0 e al livello di riferimento dei coefficienti, **anche quando l'adattamento usa Efron**.
- **Profili di sopravvivenza.** Il profilo ha un valore in più, la colonna degli strati (nell'editor dei profili compare come un campo, con i livelli presenti nel foglio). La curva usa la baseline di quello strato e `Predicted survival` riporta `Stratum`. Un livello assente fra le righe complete, o uno strato senza eventi, è rifiutato sul controllo dei profili. Il grafico segue la baseline dello strato di ogni profilo e finisce all'ultimo tempo osservato nello strato.
- **Test dei rischi proporzionali.** Usa gli insiemi a rischio separati e la stessa stima: score ed informazione si sommano fra gli strati, la trasformazione del tempo (Kaplan–Meier, rango medio, identità) è calcolata su tutte le righe come in `cox.zph`. I termini e la prova globale conservano i gradi di libertà del disegno. `Proportional hazards test setup` riporta `Strata`, `Strata levels` e `Strata with events`.
- **Residui martingala e devianza, residui di Schoenfeld grezzi.** Calcolati dentro ogni strato (la baseline del suo strato; gli insiemi a rischio dello strato) e confrontati con R. I fogli hanno una colonna `Stratum`.
- **Non disponibili con gli strati:** i residui di Schoenfeld scalati e la diagnostica Cox–Snell. Il comportamento stratificato non è stato verificato con un calcolo indipendente: il controllo è rifiutato sul controllo stesso e il dialogo lo dice.

I valori sono memorizzati a precisione piena e a schermo si vedono tutte le cifre del formato numerico dei risultati di Trama (nessuna riduzione aggiunta); Copia scrive le cifre memorizzate.

## Riferimento numerico

`survival::coxph(Surv(t, e) ~ X + Gruppo + strata(Centro), ties = "breslow" | "efron")` e `survival::cox.zph(terms = TRUE, singledf = FALSE, global = TRUE)`; le baseline sono sommate da insiemi a rischio ricostruiti indipendentemente. `tests/data/cox-strata/` contiene il campione sintetico, i valori attesi e gli script R (`oracolo.R`, `oracolo-casi.R`). Coefficienti, errori standard, log-verosimiglianza e curve coincidono a 1e-7, chi quadrato e p del test a 1e-6, conteggi e gradi di libertà esatti. Casi aggiuntivi: uno strato con sole censure, tre strati numerici con pari tempo fra strati, un livello del fattore scomparso dopo il filtro, permutazione delle righe e ridenominazione degli strati.

## Annullamento, ricette, dati

L'analisi corre nel lavoratore di sfondo come le altre regressioni di Cox con Efron o Breslow. La ricetta con `Strata` si salva nel progetto e si riapre; **Annulla/Ripeti** e una modifica ai dati (anche spostare una riga di strato) ricalcolano tutto. Una ricetta salvata prima di questa funzione non ha la chiave e si apre con **(nessuna)**.

## Cosa non è provato

La prova è su Linux con piattaforma Qt `offscreen` e con uno schermo virtuale 1920 × 1080. **NON PROVATO** su Windows: desktop nativo al 100% e al 150%, Tab e Invio nativi nel dialogo, F1 nel suo contesto e il dialogo a 1024 × 768 su schermo reale.
