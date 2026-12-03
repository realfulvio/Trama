# Confronto di due AUC dipendenti dal tempo

Scegli **Analisi di sopravvivenza → Confronta due AUC dipendenti dal tempo…** (in inglese: *Survival Analysis → Compare time-dependent AUCs*) quando due punteggi misurati all’inizio **sugli stessi soggetti** (per esempio un biomarcatore nuovo e uno già in uso, o due modelli di rischio) vanno confrontati nella capacità di separare chi ha l’evento entro t da chi ne è ancora libero dopo t, con follow-up censurato. Ogni AUC è quella della [ROC dipendente dal tempo](time-dependent-roc.it.md); qui le due AUC condividono la coorte e i pesi, e si legge la loro differenza a ogni orizzonte.

## Dati

Un foglio, una riga per soggetto, un solo insieme di tempi e stati.

| Campo | Significato |
|---|---|
| Tempo, Stato, Codice dell’evento, Codice di censura | Come nella ROC dipendente dal tempo, con gli stessi controlli. |
| Punteggio A, Verso A | Il primo punteggio e quale estremo indica il rischio. |
| Punteggio B, Verso B | Il secondo punteggio, con il suo verso. A e B devono essere due colonne diverse; valori uguali sono ammessi. |
| Identificativo | Facoltativo; un identificativo ripetuto ferma l’analisi con le due righe del foglio. |

La coorte si fissa **prima** degli orizzonti: entrano le righe con tempo, stato, punteggio A **e** punteggio B. Una riga con uno dei due punteggi vuoto o escluso esce da entrambe le AUC ed è elencata in **Dati usati** con il motivo preciso (*Punteggio A vuoto o escluso*, *Punteggio B vuoto o escluso*, *Punteggi A e B vuoti o esclusi*). Così le due AUC hanno sempre gli stessi soggetti, casi, controlli, pesi e denominatori.

## Che cosa si stima

A ogni orizzonte t: AUC(A), AUC(B) e **Differenza (B − A) = AUC(B) − AUC(A)**. Scambiando A e B cambia il segno della differenza; con due colonne identiche la differenza è esattamente 0. Casi, controlli e pesi IPCW marginali (casi 1/G(T−), controlli 1/G(t), G Kaplan–Meier della censura sull’intera coorte, evento e censura allo stesso tempo nello stesso insieme a rischio) sono quelli della ROC a un punteggio. Un orizzonte senza casi, senza controlli o con G = 0 resta nel riepilogo con il motivo e le celle vuote.

Ogni punteggio ha il suo verso e le sue soglie, nelle sue unità: con *Verso B = Punteggio più basso, rischio più alto* le soglie di B partono dal valore più piccolo.

## Intervallo bootstrap

Spento per impostazione predefinita. Ogni replica estrae una sola volta n soggetti interi con reinserimento (`Generator(PCG64(seme))`, gli stessi soggetti della ROC singola con lo stesso seme), usa quel campione per **entrambi** i punteggi e per **tutti** gli orizzonti, ricalcola **una** curva di censura sul campione e calcola la differenza dentro la replica. Una replica è valida a un orizzonte quando lì entrambe le AUC sono stimabili. L’intervallo percentile (quantili lineari) è puntuale e compare solo se almeno il 90% delle repliche richieste è valido a quell’orizzonte; altrimenti **Intervallo** dice perché manca e **Repliche valide** dice quante sono.

Il carico repliche × soggetti × orizzonti × **2 punteggi** è controllato prima del calcolo con lo stesso limite della ROC singola (400 milioni): con 50 000 soggetti e 8 orizzonti si arriva a 500 repliche. Il calcolo gira in background con avanzamento; **Annulla** lascia il progetto com’era.

Non sono inclusi: p-value, inferenza IID (funzione d’influenza, quella di `timeROC::compare`), rischi competitivi, troncamento a sinistra, correzione simultanea sugli orizzonti.

## Risultati e grafici

* **Confronto delle AUC**: Tempo, Esito, (Intervallo), N, Casi, Controlli, Censurati entro il tempo, G(t), somme dei pesi, AUC A, AUC B, Differenza (B − A) e, con il bootstrap, Repliche valide e i due limiti della differenza. Esito e Intervallo stanno a sinistra, visibili anche in una finestra stretta.
* **Coordinate ROC**: formato lungo con Punteggio (A/B), Tempo, Soglia, FPR, TPR.
* **Dati usati** e **Impostazioni del confronto delle AUC**: righe usate e motivi; nomi originali delle colonne, versi, orizzonti, seme e regole.
* **Differenza di AUC nel tempo** (grafico dell’analisi): la differenza con la linea dello zero, interrotta dove non è stimabile, e i limiti bootstrap dove esistono.
* **AUC dei due punteggi nel tempo** (facoltativo, *Aggiungi grafico collegato delle due AUC*): legge solo il riepilogo; segue i ricalcoli, si riapre e si formatta senza ripetere il calcolo.

Ogni numero conserva tutte le cifre a schermo, in copia ed esportazione.

## Verifiche

`tests/data/time_roc_compare/`: `oracolo.py` calcola con frazioni esatte su tutte le coppie caso–controllo i quattro casi del pacchetto (diretto, A/B scambiati, B più basso, identità) con 199 repliche e seme 20261203; `verifica.py` confronta i fogli della finestra con `atteso.json`. `confronto-timeROC.R` confronta i punti con `timeROC` 0.4.1 su `coorte.csv` (tempi distinti, orizzonti fra tempi osservati): scarto massimo 3·10⁻¹⁶. Sui dati con evento e censura allo stesso tempo `timeROC` toglie l’evento dall’insieme a rischio della censura e conta come casi solo T < t, mentre Trama (come `survival::survfit`) li tiene insieme e usa T ≤ t: lì i valori possono differire leggermente.

Il progetto di esempio `docs/examples/Confronto-AUC-temporali.alab` si apre con i dati del pacchetto e i suoi quattro casi (diretto, A/B scambiati, B più basso, identità con la colonna C), il grafico collegato delle due AUC e la coorte di 300 soggetti con un bootstrap a 199 repliche.
