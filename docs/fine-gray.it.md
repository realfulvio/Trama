# Regressione di Fine–Gray

Scegli **Analisi di sopravvivenza → Regressione di Fine–Gray** quando un soggetto può finire in uno di più modi, uno esclude gli altri, e vuoi sapere come i **predittori** cambiano l’**incidenza cumulativa** di una causa. I [Rischi competitivi](competing-risks.md) descrivono l’incidenza cumulativa di ogni causa e confrontano i gruppi con il test di Gray; Fine–Gray aggiunge un modello di regressione con predittori numerici e categorici e prevede l’incidenza per i profili che scrivi.

## Cosa significano i coefficienti

Il modello è quello a hazard di sottodistribuzione proporzionali di Fine e Gray (1999). L’hazard di sottodistribuzione della causa *k* tiene nell’insieme a rischio anche i soggetti che hanno già avuto un evento competitivo, quindi exp(coefficiente) è un **hazard ratio di sottodistribuzione (sHR)**. Uno sHR maggiore di 1 vuol dire un’incidenza cumulativa della causa *k* più alta a ogni tempo; **non** è un hazard ratio causa-specifico e non confronta il tasso della causa *k* tra i soggetti ancora liberi da ogni evento. Per quella domanda serve un modello di Cox sulla causa *k* con gli eventi competitivi trattati come censure. I due possono non essere d’accordo, e ognuno è corretto per la propria domanda.

## Dati

Una riga per soggetto, con covariate fisse.

| Campo | Significato |
|---|---|
| Tempo | Tempo al primo evento o alla censura, zero o positivo. |
| Stato | Il codice di censura o uno dei codici degli eventi. I codici si leggono come li contiene la colonna: interi per una colonna numerica, testo così com’è scritto (`ricaduta`, `altra`, `censura`). |
| Codice di censura | Il codice di un soggetto censurato. |
| Codici degli eventi | Tutti i codici di evento, separati da punto e virgola, per esempio `1; 2` oppure `ricaduta; altra`. Fino a sei. |
| Causa d’interesse | Il codice di evento che si modella. Ogni altro codice di evento è un evento competitivo. |
| Predittori | Fino a 16 colonne. Una colonna di testo è sempre categorica; spunta **Categorico** per codificare una colonna numerica per livelli. |

Una riga con tempo, stato o predittore vuoto o escluso resta fuori dal modello ed è contata in *Righe omesse (incomplete)*. Uno stato che non è né il codice di censura né un codice di evento ferma l’analisi indicando la riga del foglio; lo stesso vale per un tempo negativo o non numerico e per un testo in un predittore numerico. La finestra propone i codici leggendo la colonna Stato (uno `0` o un codice che inizia con `cens` come censura).

La censura è un’unica distribuzione di Kaplan–Meier per tutti i soggetti. Entrata ritardata, covariate dipendenti dal tempo, cluster, pesi dei casi e censura che dipende dalle covariate non sono supportati.

### Predittori categorici

Ogni predittore categorico ha un indicatore per ogni livello tranne il **livello di riferimento**, scelto nella pagina **Modello**; il coefficiente di un livello lo confronta con il riferimento. Gli altri livelli seguono l’ordine dell’elenco, e l’ordine si salva con la ricetta, così riaprendo un progetto si ottengono gli stessi termini. Fino a 50 livelli per predittore e 60 termini del modello in tutto.

## Previsione e grafico

La griglia **Profili** ha un’etichetta e una colonna per predittore. Un valore numerico vuoto vale 0 e una categoria vuota è il livello di riferimento, quindi un profilo con tutte le celle vuote è il profilo di **base**. Senza profili si usa la base.

**Tempi** elenca, separati da punto e virgola, i tempi a cui si riporta per ogni profilo l’incidenza cumulativa prevista

  F(t | x) = 1 − exp(−H₀(t)·exp(x′β))

dove H₀ è l’hazard cumulativo di sottodistribuzione di Breslow al profilo di base. F è una funzione a gradini continua a destra, compresa fra 0 e 1. Un tempo oltre l’ultimo tempo osservato resta vuoto ed è segnato **Oltre il follow-up**: lì il modello non dice niente.

**Mostra grafico** disegna F(t | x) a gradini, una curva per profilo, da 0 all’ultimo tempo osservato. È un normale grafico di Trama: Inspector, Formato grafico ed esportazioni funzionano come sempre.

Se cambi solo profili, tempi o grafico il modello già stimato viene riusato; se cambi dati, codici o predittori viene stimato di nuovo.

## Risultati

* **Fine–Gray: coefficienti**: Termine, Coefficiente, ES robusto, z, p, sHR e il suo intervallo di confidenza.
* **Fine–Gray: modello**: soggetti usati, righe omesse, eventi d’interesse, eventi competitivi, censurati, tempi distinti con un evento, ultimo tempo osservato, ultimo tempo con un evento d’interesse, log pseudo-verosimiglianza, iterazioni, e il chi quadrato di Wald robusto di tutti i coefficienti con gradi di libertà e p.
* **Fine–Gray: livelli di riferimento** (solo con predittori categorici): il riferimento e i livelli in ordine.
* **Fine–Gray: base**: a ogni tempo con un evento d’interesse, gli eventi, il numero a rischio pesato, H₀(t) e l’incidenza cumulativa di base.
* **Fine–Gray: profili**: i valori usati per ogni profilo, il predittore lineare x′β e lo sHR rispetto alla base.
* **Fine–Gray: incidenza prevista** (solo se Tempi è compilato): Profilo, Tempo, Incidenza cumulativa e Stato.
* **Fine–Gray: impostazioni**: la ricetta e le convenzioni qui sotto, a parole.

Ogni numero mostra tutte le cifre del calcolo; copia ed esportazione le scrivono tutte.

## Come si calcola

La stima è la verosimiglianza parziale di Cox pesata che R ottiene con `survival::finegray` seguito da `coxph(..., weights = fgwt, cluster = id)`:

* Un soggetto con un evento competitivo al tempo T resta nell’insieme a rischio dopo T con peso G(t−)/G(T−), dove G è la stima di Kaplan–Meier della distribuzione di censura; una censura in parità con un evento è contata subito dopo.
* I pareggi si trattano con il metodo di Breslow; la stima è Newton–Raphson con dimezzamento del passo.
* Gli errori standard sono il **sandwich robusto** I⁻¹(Σᵢ UᵢUᵢ′)I⁻¹, con i residui score pesati sommati per soggetto. I pesi di censura sono trattati come noti, come fa `coxph`. È la varianza che R riporta come `robust se` e può differire di poco da quella della funzione `cmprsk::crr`, che tiene conto anche della stima di G.
* Intervalli e p sono di Wald sul coefficiente, con l’intervallo esponenziato per lo sHR.

Il lavoro cresce con n·p², non con n², quindi 50 000 soggetti con quattro covariate si stimano in una frazione di secondo. **Annulla** nella finestra di avanzamento ferma la stima.

### Quando l’analisi si ferma

L’analisi si ferma con un messaggio sul campo da correggere quando la causa d’interesse non compare mai, quando un predittore è costante o combinazione lineare degli altri (il termine viene indicato), quando un predittore è scelto due volte, quando un coefficiente diverge (separazione: un livello o un lato di un predittore non ha eventi d’interesse; il termine viene indicato) e quando Newton–Raphson non converge in 60 iterazioni.

## Verifiche con R

`tests/data/fine_gray/` contiene i dati, lo script R (`oracolo.R`) e i valori attesi per entrambe le cause dell’esempio di 120 soggetti: coefficienti, ES robusti, sHR e incidenza prevista per i profili A0 (x = 0, gruppo A) e B1 (x = 1, gruppo B) ai tempi 3, 8 e 14. Trama li riproduce con differenze sotto 1e-6. Un secondo insieme di dati indipendente, con pareggi e con tempi tutti distinti, è verificato allo stesso modo, e senza eventi competitivi coefficienti ed ES robusti coincidono con quelli di `coxph`.

Il progetto di esempio `docs/examples/Fine-Gray.alab` si apre con i dati e l’analisi pronti.

## Non incluso

Covariate dipendenti dal tempo, entrata ritardata, soggetti raggruppati o pesati, censura dipendente da covariate o strati, la varianza di `cmprsk::crr` e bande di confidenza dell’incidenza prevista.

## Riferimenti

* J. P. Fine, R. J. Gray (1999), *A proportional hazards model for the subdistribution of a competing risk*, Journal of the American Statistical Association 94, 496–509.
* R. B. Geskus (2011), *Cause-specific cumulative incidence estimation and the Fine and Gray model under both left truncation and right censoring*, Biometrics 67, 39–49.
* T. Therneau, C. Crowson, E. Atkinson, *The Fine–Gray model*, vignetta `compete` del pacchetto R survival.
