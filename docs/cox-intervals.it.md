# Regressione di Cox con intervalli (inizio, fine]

[English](cox-intervals.md) · [Cox stratificato](cox-strata.md) · [Presentazione](../README.md)

Serve quando un soggetto è seguito in più periodi e una covariata cambia fra un periodo e l'altro (una dose, una terapia che parte più tardi, un valore di laboratorio), oppure quando i soggetti entrano nello studio dopo il tempo 0 (ingresso ritardato). In **Analisi → Analisi di sopravvivenza → Regressione di Cox** la pagina **Variabili** ha **Formato del tempo**. **Tempo singolo** è il valore iniziale e funziona come prima: i progetti salvati con le versioni precedenti si aprono così e danno gli stessi fogli, bit per bit. **Intervalli (inizio, fine]** legge una riga per intervallo.

![Insiemi a rischio, tema scuro](media/cox-intervals/risk-sets-it.png)

## Dati

| Campo | Significato |
| --- | --- |
| ID soggetto | Il soggetto a cui appartiene l'intervallo. Testo o numeri. |
| Inizio | Inizio dell'intervallo, 0 o più. All'inizio il soggetto **non** è ancora a rischio. |
| Fine | Fine dell'intervallo, maggiore di Inizio. Con Intervalli il campo Tempo si chiama Fine. |
| Evento | Il codice dell'evento sull'intervallo che termina con l'evento, il codice di censura sugli altri. |
| Predittori | Costanti dentro un intervallo, liberi di cambiare da un intervallo al successivo. |
| Strati | Facoltativo, uno strato per soggetto. |

Un intervallo (inizio, fine] è a rischio al tempo *t* se inizio < *t* ≤ fine. Un soggetto che entra in un tempo di evento non fa parte dell'insieme a rischio di quel tempo, e una lacuna fra due intervalli di un soggetto vuol dire che durante la lacuna il soggetto non è a rischio (il foglio **Note sugli intervalli** elenca questi soggetti).

**Controlli che fermano il calcolo.** L'errore nomina il soggetto e le righe, sul controllo che contiene la colonna: intervalli dello stesso soggetto che si sovrappongono, un evento su un intervallo che non è l'ultimo del soggetto, uno strato che cambia dentro un soggetto, un intervallo vuoto (inizio ≥ fine), un inizio sotto 0, un estremo che non è un numero. Anche una riga senza ID soggetto ferma il calcolo.

**Soggetti esclusi.** Una cella vuota, esclusa o non numerica in Inizio, Fine, Evento, in un predittore o nello strato esclude **tutto il soggetto**, non solo quella riga: il foglio **Soggetti esclusi** riporta il soggetto, le righe, la colonna e il motivo. Le righe completamente vuote sono ignorate.

## Opzioni

- **Pari merito:** Efron (iniziale) o Breslow. I pari merito esatti (condizionali) sono rifiutati sul controllo Pari merito.
- **Errori standard:** Del modello (iniziale) o Robusti (cluster per soggetto), lo stimatore sandwich sommato per soggetto, come `coxph(..., cluster = ID)`. Con gli errori robusti il foglio Coefficients conserva l'errore del modello nella colonna **ES del modello**. Con Tempo singolo la scelta robusta è rifiutata.

## Risultati

- **Coefficients** (le schede già presenti nella regressione di Cox restano con il nome inglese): stima, errore standard, intervallo al 95%, p, hazard ratio e suo intervallo.
- **Model:** soggetti, intervalli, eventi, soggetti e righe esclusi, strati con eventi, log-verosimiglianza del modello nullo e di quello stimato, test del rapporto di verosimiglianza, iterazioni.
- **Reference levels**, **Strata** (soggetti, intervalli ed eventi per strato).
- **Insiemi a rischio:** per ogni tempo di evento e strato, gli intervalli a rischio, gli eventi, l'incremento del rischio di base e il **rischio cumulato di base** con i predittori numerici = 0 e quelli categoriali al livello di riferimento (non centrato: `basehaz(fit, centered = FALSE)`).
- **Note sugli intervalli:** pari merito, errori standard, regola dell'insieme a rischio, riferimento del rischio di base, lacune, cosa non è disponibile.

Tutte le cifre sono conservate e mostrate con il formato dei risultati di Trama; Copia scrive le cifre memorizzate.

**Non disponibili con gli intervalli:** pari merito esatti, profili di sopravvivenza e relativo grafico, residui, diagnostica di Schoenfeld e di Cox–Snell, test dei rischi proporzionali. Il dialogo lo dice sopra i campi e rifiuta ciascuno sul proprio controllo.

## Calcolo

Gli insiemi a rischio si costruiscono con una sola scansione degli estremi ordinati e somme progressive: tempo e memoria crescono con il numero di intervalli, non con intervalli × tempi di evento. Su 50.000 intervalli (due strati, quattro predittori) un calcolo con i fogli richiede circa un secondo. Il calcolo si può annullare e un calcolo annullato non pubblica nulla. Il risultato non dipende dall'ordine delle righe.

## Riferimento numerico

`survival::coxph(Surv(inizio, fine, evento) ~ X + Arm + strata(Sito), ties = "efron" | "breslow", cluster = ID)` e `basehaz(centered = FALSE)`. `tests/data/cox-intervals/` contiene i dati sintetici, i valori attesi, lo script R e un oracolo Python indipendente; coefficienti, errori standard, hazard ratio, log-verosimiglianza e rischio cumulato coincidono entro 1e-7.

Il progetto d'esempio [Cox-intervalli.alab](examples/Cox-intervalli.alab) contiene i dati e il calcolo robusto.
