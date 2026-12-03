# Regressione logistica di Firth

**Analizza → Regressione logistica di Firth…** (inglese: Analyze → Firth logistic regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, subito dopo la logistica multinomiale) stima una regressione logistica binaria con la **verosimiglianza penalizzata di Firth**. Serve quando la logistica ordinaria non dà stime finite o le dà molto distorte: campioni piccoli, eventi rari, **separazione completa o quasi completa** (un predittore, o una combinazione di predittori, divide perfettamente eventi e non eventi).

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato è un'analisi come le altre: si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Logistica-Firth.alab`.

## Il modello

Con *p* = P(evento | x) e η = Xβ = logit(p), le stime massimizzano

    logL*(β) = logL(β) + ½ · log det(X'WX),   W = diag(p·(1 − p))

cioè la log-verosimiglianza binomiale più la penalità di Jeffreys. La penalità è calcolata **sempre sul disegno completo** (intercetta e tutti i termini), anche nei profili e nel modello nullo. Le stime restano finite anche con dati separati: nel caso del pacchetto con separazione completa la soluzione è quella satura nota, β₀ = −ln 13 e β₁ = ln 221.

L'algoritmo è uno scoring di Fisher sullo score modificato `X'[y − p + h·(½ − p)]`, dove *h* sono le leve della matrice *W*^½X(X'WX)⁻¹X'*W*^½. Le leve si ottengono dal fattore di Cholesky *p*×*p*, senza mai costruire la matrice *n*×*n*. I predittori continui sono centrati e scalati per la stima e i risultati sono riportati alla scala originale; le colonne 0/1 restano come sono. Il passo è limitato a 5 in norma infinito e dimezzato finché la funzione obiettivo non cresce (al massimo 200 iterazioni).

- **Risposta**: esattamente **due esiti** nelle righe complete (numeri o testo). La **classe evento** è quella di cui si stima il log-odds; scegliere l'altro esito cambia il segno di tutti i coefficienti e lascia uguali errori standard e valori p.
- **Predittori numerici** entrano come sono; **predittori di testo**, e i numeri segnati *categorici*, entrano con un livello di riferimento e un termine per ogni altro livello (`Gruppo [Dose $]`). Il riferimento predefinito è il primo livello nell'ordine del foglio.
- Fino a **32 coefficienti** compresa l'intercetta (31 predittori), fino a 500.000 righe.
- **Solo intercetta**: si modella la sola proporzione di eventi. Il test del rapporto di verosimiglianza penalizzata del modello resta vuoto.

## Intervalli e test

Due scelte nella pagina *Modello*:

- **Profilo di verosimiglianza penalizzata** (predefinito). Per ogni coefficiente β_j la funzione profilo fissa β_j e ristima gli altri; il limite di confidenza è il punto in cui `2·[logL*(β̂) − logL*_profilo(β_j)]` arriva al quantile χ²₁ del livello scelto (3,841458820694124 al 95%). Gli intervalli possono essere **asimmetrici** e restano validi con dati separati. Il valore p è il test del rapporto di verosimiglianza penalizzata con β_j = 0 (χ² con 1 gdl).
- **Wald**: stima ± z·ES, con ES da (X'WX)⁻¹ alla stima; valore p dalla z di Wald. È più veloce con molte righe, ma con separazione l'intervallo di Wald è poco affidabile.

Un limite che non si può stimare resta vuoto e la colonna *Stato* dice perché: il profilo non raggiunge la soglia nell'intervallo di ricerca, la matrice d'informazione è diventata singolare, oppure una stima vincolata non è andata a convergenza. Lo stesso per il test con β_j = 0.

Il calcolo dei profili si può **annullare**: resta l'ultimo risultato completo, mai uno parziale. I profili già calcolati per un livello di confidenza sono riusati se torni a quel livello.

### Confronto con R (logistf)

Sui tre casi del pacchetto le stime, gli intervalli di profilo, i valori p, la log-verosimiglianza penalizzata e quella nulla coincidono con `logistf` 1.26.1 (`firth = TRUE, pl = TRUE, flic = FALSE`) entro 1e-8. Gli **errori standard** invece seguono la specifica: (X'WX)⁻¹ alla stima. `logistf` usa la matrice aumentata X'W(1 + h)X, quindi i suoi ES (e i suoi intervalli di Wald) sono un po' diversi. Lo script di confronto è `tests/data/firth_logit/logistf_confronto.R`; Trama non ha nessuna dipendenza da R.

## Il dialogo

Quattro pagine; **Invio** esegue, **Esc** annulla, **Tab** attraversa ogni tabella e ogni casella (nelle tabelle le frecce cambiano riga e la barra spaziatrice spunta). Il dialogo sta in 1024×768.

1. **Dati.** *Risposta (due esiti)*, *Classe evento* e una tabella con una riga per colonna: *Predittori* (spunta) e *Categorico*. Le colonne di testo sono sempre categoriche. Alla prima apertura il dialogo propone una colonna 0/1, altrimenti la prima colonna con due valori distinti, e come evento l'esito «1» o il secondo esito.
2. **Modello.** *Livelli di riferimento* (uno per predittore categorico), *Solo intercetta*, *Intervalli e test*, *Livello di confidenza (%)* (virgola o punto).
3. **Previsione.** Il foglio a cui applicare il modello e, per ogni predittore, la colonna di quel foglio da cui leggerlo. Le colonne con lo stesso nome sono abbinate subito; le altre restano «(scegli una colonna)» e l'analisi non parte finché non le scegli.
4. **Grafico.** *Mostra grafico*, il predittore continuo sull'asse X e i valori a cui tenere fermi gli altri (vuoto = media per un predittore continuo, livello di riferimento per uno categorico).

Un errore riporta il dialogo sulla pagina e sul campo giusti, con il messaggio sotto il titolo. Tutto quello che non richiede una stima (colonne, esiti, livelli, foglio di previsione) è controllato prima del calcolo.

## Righe usate, escluse e incomplete

Contano solo le colonne scelte (risposta e predittori):

- **esclusa**: almeno una di quelle celle è esclusa con *Modifica → Escludi*;
- **incompleta**: manca la risposta o un predittore;
- **usata**: tutto il resto.

Una riga con i predittori completi ma **senza risposta** non entra nella stima ma riceve comunque una probabilità nella tabella *Predizioni* (stato *Solo prevista*).

Casi rifiutati con un messaggio sul campo giusto: risposta con un solo esito o con più di due (per più classi c'è la logistica multinomiale), meno righe che coefficienti, un termine costante o combinazione dei precedenti (**rango insufficiente**, con il nome del termine), problema numerico (X'WX non definita positiva) e mancata convergenza.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Coefficienti** | per ogni termine: Stima, ES, Odds ratio, IC inferiore e superiore, OR inferiore e superiore, Test (*z di Wald* o *Chi quadrato RV penalizzato*), Statistica, p, Stato |
| **Riepilogo del fit** | risposta, classe evento, righe usate / escluse / incomplete, eventi, non eventi, parametri, log-verosimiglianza penalizzata e non penalizzata, log-verosimiglianza penalizzata nulla, chi quadrato RV penalizzato del modello con gdl e p, inferenza, livello di confidenza, iterazioni, max \|score modificato\| |
| **Predizioni** | per ogni riga del foglio di stima: riga d'origine, esito, evento (0/1), logit, probabilità, stato (*Stimata*, *Solo prevista*, *Esclusa*, *Predittore mancante*…) e motivo |
| **Predittori** | tipo, livello di riferimento, livelli e termini |
| **Note** | la penalità, il metodo degli intervalli e l'avviso che **la penalità può attrarre le probabilità previste verso 0,5**, soprattutto con campioni piccoli o separazione |
| **Associazione delle colonne**, **Predizioni sul foglio** | con un foglio di previsione, vedi sotto |
| **Profilo del grafico**, **Dati della curva** | con il grafico, vedi sotto |

La log-verosimiglianza penalizzata è sulla scala dei predittori originali (come `loglik` di `logistf`). Il chi quadrato del modello confronta il modello con quello a pendenze nulle, con la penalità sempre sul disegno completo. A schermo e nei file ci sono **tutte le cifre**.

## Applicare il modello a un altro foglio

La tabella **Predizioni sul foglio** ha **una riga per ogni riga del foglio**, nell'ordine del foglio, con riga d'origine, logit, probabilità, stato e motivo. Restano senza probabilità, con motivi distinti:

- **Predittore mancante**: la cella del predittore è vuota (il motivo dice la colonna);
- **Livello sconosciuto**: un livello che non era nei dati di stima (colonna e valore);
- **Valore non valido**: testo o numero non finito in un predittore continuo.

| Cambia | Effetto |
| --- | --- |
| una cella del foglio di **previsione** | si rifanno solo le previsioni: **nessuna nuova stima e nessun nuovo profilo** |
| una cella, un'esclusione o una riga del foglio di **stima** | nuova stima, con il normale ricalcolo |
| passare da Profilo a Wald e tornare | nessuna nuova stima; i profili già calcolati sono riusati |
| Annulla / Ripeti | tornano i risultati di prima, senza rifare una stima già fatta |
| il grafico (titolo, stile, dimensioni, tema, esportazione) o l'esportazione delle tabelle | **nessuna nuova stima** |

Il foglio di previsione non può essere quello dell'analisi. Se sparisce, il risultato chiede di collegarne un altro; rinominare un foglio aggiorna la ricetta.

## Il grafico

Probabilità dell'evento (0–1) in funzione di un predittore continuo, dall'osservato minimo al massimo, con la **banda di Wald** del livello scelto (calcolata sul logit e riportata in probabilità). Gli altri predittori stanno ai valori della tabella *Profilo del grafico* (ruolo *Asse X* / *Fisso*, origine *Predefinito* / *Ricetta*); *Dati della curva* contiene i punti della curva e della banda. Il grafico si ridisegna e si esporta senza rifare la stima.

## Prestazioni

Su 50.000 righe e 8 coefficienti (intercetta, 5 continui, un fattore a 3 livelli; container Linux, Python 3.13): stima con Wald circa 1,2 s; con i profili circa 5,5 s per 8 profili (127 stime vincolate), con un picco di memoria Python/NumPy sotto 50 MiB; la stessa ricetta una seconda volta non rifà né stima né profili (circa 1,1 s, la sola lettura del foglio). Annullare un profilo in corso ferma il calcolo in meno di 10 ms. Lo script è `tests/bench_firth.py`.
