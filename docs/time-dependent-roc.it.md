# ROC dipendente dal tempo

Scegli **Analisi di sopravvivenza → ROC dipendente dal tempo** (in inglese: *Survival Analysis → Time-dependent ROC*) quando un punteggio misurato all’inizio (un biomarcatore, un punteggio di rischio, la previsione di un modello) deve separare chi ha l’evento **entro il tempo t** da chi ne è ancora libero **dopo t**, e il follow-up è censurato. Una normale [curva ROC](independent-roc-curves.md) richiede un esito noto per ogni soggetto; qui l’esito dipende dall’orizzonte, e chi è censurato prima dell’orizzonte non ha esito.

## Definizione

L’analisi usa la definizione cumulativa/dinamica (Heagerty et al. 2000; Blanche et al. 2013). All’orizzonte t:

* i **casi** sono i soggetti con l’evento a T ≤ t;
* i **controlli** sono i soggetti con T > t, che in seguito abbiano l’evento o siano censurati;
* un soggetto **censurato entro t** non è in nessuno dei due gruppi.

I soggetti censurati sono sostituiti da pesi (IPCW marginale): un caso pesa 1/G(T−) e un controllo 1/G(t), dove G è la stima di Kaplan–Meier della distribuzione di censura sull’intera coorte. Al tempo u è a rischio ogni soggetto con T ≥ u, quindi un evento e una censura allo stesso tempo condividono l’insieme a rischio immediatamente precedente.

I pesi sono corretti quando la censura è **indipendente dal tempo dell’evento e dal punteggio**. Se chi ha un punteggio alto esce dallo studio più spesso, l’AUC è distorta; questa analisi non può accorgersene né correggerla.

## Dati

Una riga per soggetto, con il punteggio misurato una volta.

| Campo | Significato |
|---|---|
| Tempo | Tempo all’evento o alla censura, zero o positivo. |
| Stato | Il codice dell’evento o quello di censura. I codici si leggono come li contiene la colonna: numeri interi per una colonna numerica, testo così com’è scritto (`morte`, `censura`). |
| Codice dell’evento / Codice di censura | Proposti dalla colonna Stato (`1`/`0`, oppure un codice che inizia con `cens` come censura). |
| Punteggio | Una colonna numerica. |
| Verso | **Punteggio più alto, rischio più alto** oppure **Punteggio più basso, rischio più alto**. Non viene dedotto dai dati. |
| Identificativo | Facoltativo. Se indicato, un identificativo ripetuto ferma l’analisi con le due righe del foglio. |

Una riga con tempo, stato o punteggio vuoto o escluso viene lasciata fuori ed elencata in **Dati usati** con il motivo. Uno stato che non è nessuno dei due codici, un tempo negativo o non numerico, o del testo nel punteggio fermano l’analisi con la riga del foglio. La coorte e G sono fissati prima di leggere gli orizzonti, quindi aggiungere un orizzonte non cambia mai i soggetti usati.

## Orizzonti e grafici

**Orizzonti** accetta fino a 50 tempi finiti e distinti, zero o positivi, separati da punto e virgola: `1; 3,5; 5` oppure `1; 3.5; 5`. Il rapporto li elenca in ordine crescente; la ricetta li conserva come sono stati scritti.

Ogni orizzonte ha la sua riga nel riepilogo anche quando lì non si può stimare nulla. L’AUC resta vuota e la colonna **Esito** del riepilogo dice perché: *Nessun caso entro questo tempo*, *Nessun controllo dopo questo tempo*, *Né casi né controlli* oppure *Peso di censura non calcolabile* (G vale 0 perché tutti i soggetti ancora a rischio sono stati censurati).

**Grafico ROC** disegna una curva ROC per ogni orizzonte con AUC, da (0, 0) a (1, 1), con la diagonale del caso. **Aggiungi grafico AUC collegato** (proposto quando si crea l’analisi) aggiunge un secondo grafico con l’AUC in funzione del tempo, collegato al foglio di riepilogo: segue ogni ricalcolo, si riapre dal progetto e si formatta per conto suo, la linea si interrompe dove l’AUC non è stimabile e la linea tratteggiata segna 0,5. Cambiare solo i grafici riusa la stima.

## Intervallo bootstrap

Spento per impostazione predefinita. Quando è acceso, ogni replica estrae con reinserimento n soggetti interi, lo stesso campione per tutti gli orizzonti, e ricalcola G e ogni AUC su quel campione. Una replica senza casi o senza controlli a un orizzonte viene scartata solo per quell’orizzonte; **Repliche valide** conta le altre. I limiti percentili compaiono solo quando almeno il 90% delle repliche richieste è valido a quell’orizzonte, altrimenti **Intervallo** dice perché mancano.

* Repliche: da 199 a 10 000 (predefinite 1999). Seme: da 0 a 2⁶⁴ − 1, salvato con la ricetta; lo stesso seme dà gli stessi limiti.
* Gli intervalli sono **puntuali**: ciascuno copre l’AUC al suo orizzonte, non l’intera curva dell’AUC nel tempo.
* Il carico repliche × soggetti × orizzonti viene controllato prima di estrarre qualsiasi campione e rifiutato oltre 400 milioni; 1999 repliche su 50 000 soggetti e 4 orizzonti è la misura di quel limite.
* Il bootstrap gira in background con la barra di avanzamento. **Annulla** lo ferma e lascia il progetto com’era.

## Risultati

* **Riepilogo AUC**: Tempo, N, Casi, Controlli, Censurati entro il tempo, G(t), Somma dei pesi dei casi, Somma dei pesi dei controlli, AUC ed Esito; con il bootstrap anche Repliche valide, i limiti inferiore e superiore e Intervallo.
* **Coordinate ROC**: Tempo, Soglia, FPR, TPR per ogni orizzonte con AUC. Il primo punto è (0, 0) con la soglia vuota; l’ultimo è (1, 1). Le soglie sono nelle unità del punteggio; punteggi uguali formano un solo punto. Un punteggio che appartiene solo a soggetti non classificati (censurati prima dell’orizzonte) non dà punti.
* **Dati usati**: ogni riga del foglio con riga di origine, identificativo, tempo, codice, punteggio, evento o censura, usata o no, e il motivo.
* **Impostazioni della ROC dipendente dal tempo**: la ricetta e le convenzioni descritte sopra, a parole.

Ogni numero conserva le cifre del calcolo; copia ed esportazione le scrivono tutte.

## Come si calcola

I soggetti vengono ordinati per tempo una volta sola e i punteggi vengono messi in ordine una volta sola. Ogni orizzonte è poi fatto di due conteggi pesati sui gruppi di punteggio e di una somma cumulativa, quindi 50 000 soggetti e 8 orizzonti richiedono molto meno di un secondo. L’AUC è l’area trapezoidale sotto la curva pesata, uguale alla quota pesata delle coppie caso–controllo in cui il caso ha il punteggio più a rischio, con mezzo punto per i pareggi.

## Verifiche

`tests/data/time_roc/` contiene l’esempio di 9 soggetti della specifica e il suo verificatore. All’orizzonte 3,5 l’AUC è 0,8277777777777776 e a 5 è 0,7791411042944785 con punteggio più alto a rischio più alto, oppure 0,22085889570552147 con il verso opposto; gli orizzonti 0 e 8 non hanno AUC e riportano il motivo. I valori coincidono anche con un calcolo a frazioni esatte su tutte le coppie caso–controllo, e G coincide con `survival::survfit` sullo stato scambiato.

Rispetto a R `timeROC` 0.4.1 (`weighting = "marginal"`, R 4.3.3) AUC e punti della curva coincidono entro 2 × 10⁻¹⁶ sull’esempio e su un insieme di 300 soggetti con tempi tutti distinti. Possono differire quando un evento e una censura avvengono allo stesso tempo: `timeROC` toglie l’evento dall’insieme a rischio della censura in quel tempo, Trama li tiene entrambi come fa `survfit`. Su un insieme di 300 soggetti con pareggi di questo tipo la differenza più grande è stata 8,3 × 10⁻⁴. Applicando nel test la regola di `timeROC` si ottengono esattamente i suoi numeri.

Il progetto di esempio `docs/examples/ROC-dipendente-dal-tempo.alab` si apre con i dati, l’analisi, entrambi i grafici e un calcolo con bootstrap.

## Non incluso

Definizione incidente/dinamica e altre definizioni di casi e controlli, rischi competitivi, censura dipendente dalle covariate (IPCW con Cox), punteggi che cambiano nel tempo, bande di confidenza simultanee, errori standard da funzioni di influenza e test di confronto fra due punteggi.
