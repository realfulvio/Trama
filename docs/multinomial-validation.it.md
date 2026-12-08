# Validazione della regressione logistica multinomiale

Un modello multinomiale classifica sempre meglio le righe con cui è stato stimato che righe nuove. La scheda **Validazione** di **Regressione logistica multinomiale** misura quanto il modello regge fuori dal campione di stima, in due modi alternativi: con la validazione incrociata sullo stesso foglio, oppure su un secondo foglio del progetto valutato con la stima già fatta.

La scheda è spenta in ogni ricetta esistente. Finché non la si accende, la ricetta non riceve nessuna delle sue chiavi e i fogli dei risultati restano identici a quelli di prima.

## La scheda Validazione

| Campo | Significato |
|---|---|
| Modalità | Disattivata, Incrociata o Foglio esterno. Con il modello di sola intercetta la validazione non è disponibile. |
| Fold | Da 2 a 10 (5 di base), per i fold stratificati. |
| Seme | Da 0 a 2³² − 1. Stesso seme, stessi fold: il seme si salva con la ricetta. |
| Colonna dei fold | *(stratificati per classe)*, oppure una colonna del foglio di stima con da 2 a 10 valori distinti, numeri o testo. Le colonne del modello non sono proposte. |
| Foglio di validazione | Un altro foglio dati del progetto. Il foglio di stima stesso non compare. |
| Colonne di validazione | Una riga per la classe osservata e una per ogni predittore, ciascuna con una colonna del foglio esterno. Le colonne con lo stesso nome vengono proposte; per le altre la scelta è esplicita. |
| Fasce di calibrazione | Da 2 a 20 (10 di base). |
| Grafico di calibrazione collegato | Proposto per una validazione nuova; il grafico si aggiunge una volta sola. |

Gli errori che non richiedono una stima (seme non intero, foglio non scelto, colonna non associata, assente o usata due volte, colonna dei fold che è anche una colonna del modello) vengono segnalati sulla scheda prima che parta il calcolo, con il cursore sul campo da correggere. Una colonna dei fold con un solo valore, più di dieci o una cella vuota su una riga del modello si scopre solo leggendo le righe usate: la stima principale resta, la validazione risulta **Incompleta** e la nota del riepilogo dice quale riga o quanti valori.

## Validazione incrociata

Le righe usate dal modello si dividono in K fold. Con i fold stratificati, un generatore `PCG64` inizializzato con il seme mescola le righe di ogni classe (nell'ordine delle classi della ricetta) e le distribuisce a giro dal fold 1 in poi; dentro ogni classe i fold differiscono al massimo di una riga. Con una colonna dei fold valgono i suoi valori, anche testuali.

Ogni fold si stima una volta, solo sulle sue righe di addestramento: da lì vengono anche la standardizzazione dei predittori continui e i livelli dei predittori categorici. Le righe lasciate fuori ricevono le probabilità della stima che non le ha viste. In tutto si fanno K + 1 stime: quella principale e una per fold.

Un fold che non si può stimare non viene mai tolto in silenzio. Succede quando alle righe di addestramento manca una classe, manca un livello che serve alle righe tenute fuori, le righe sono troppo poche per i coefficienti, oppure la stima si ferma per separazione, rango o convergenza. Il foglio **Fold di validazione** dice quale fold e perché; la stima principale e i suoi fogli restano, i fold riusciti tengono le loro misure, le misure complessive restano vuote e lo stato dice **Incompleta**.

## Foglio esterno

Il secondo foglio viene valutato con la stima del foglio di stima, senza ristimarla. Ogni riga riceve un esito:

* **OK**: prevista e conteggiata.
* **Valore mancante**, **Escluso**, **Non numerico**, **Livello nuovo**: un predittore non si può usare, quindi la riga non ha previsione.
* **Classe sconosciuta** o **Classe assente**: la riga è prevista, ma resta fuori da tutte le misure.

Le righe vuote in tutte le celle si saltano. Nulla viene riscritto nei fogli di origine.

## Misure

Le misure si calcolano su tutte le righe valutabili insieme, non come media dei fold.

* **Accuratezza**: quota di righe la cui classe prevista è quella osservata. La classe prevista è quella con la probabilità più alta; un pareggio entro 10⁻¹² relativo va alla classe che viene prima nell'ordine, come nella regressione principale.
* **Log loss**: −media(ln p della classe osservata), con ln p dal log-softmax stabile dei punteggi lineari, così una probabilità molto piccola non diventa ln 0.
* **Brier multiclasse**: media sulle righe della somma sulle classi di (p − osservato)². Non è divisa per il numero di classi, quindi va da 0 a 2.

Il riepilogo riporta anche quante righe sono state lette, previste e valutate, e quante sono rimaste fuori. Senza righe valutabili le misure restano vuote e la nota dice perché.

## Calibrazione

Per ogni classe, contro tutte le altre: fasce di uguale ampiezza su [0, 1], chiuse a sinistra e aperte a destra, con l'ultima che comprende anche 1. Una probabilità entro 10⁻¹⁰ da un bordo (sulla scala del numero di fasce) va nella fascia che comincia lì, così un valore come 2/5 non scivola nella fascia sotto per un arrotondamento. Le fasce vuote restano in tabella con n = 0 e statistiche vuote.

Il **grafico di calibrazione** mette per ogni classe la probabilità prevista media contro la frequenza osservata, solo sulle fasce non vuote, con la diagonale della calibrazione perfetta e il numero di righe accanto a ogni punto. Legge solo il suo foglio: cambiarne lo stile, esportarlo in PNG, SVG o PDF o riaprire il progetto non rifà nessuna stima.

## Risultati

Prima i fogli consueti della regressione multinomiale (e la previsione su un altro foglio, se c'è), poi:

* **Riepilogo validazione**: modalità, stato, righe lette, previste, valutate e fuori misura, accuratezza, log loss, Brier e nota.
* **Fold di validazione** (solo incrociata): righe di addestramento e tenute fuori, misure, iterazioni, esito e motivo di ogni fold.
* **Righe di validazione**: quante righe per esito, e se sono previste e conteggiate.
* **Predizioni di validazione**: ogni riga con riga di origine, fold, classe osservata e prevista, P(classe) per ogni classe, esito, conteggio e motivo.
* **Confusione di validazione**: righe osservate, colonne previste. Nell'incrociata anche **Confusione per fold**.
* **Calibrazione di validazione** e **Impostazioni della validazione**, con le regole qui sopra scritte per esteso.

Ogni numero conserva le cifre del calcolo; copia ed esportazione le scrivono tutte.

## Ricalcolo

La stima principale resta in memoria finché non cambiano i dati di stima o il modello; anche le stime dei fold restano in memoria per gli stessi dati e la stessa divisione. Quindi:

* cambiare il foglio esterno, o passare da Incrociata a Foglio esterno, non fa nessuna stima;
* cambiare solo le fasce o lo stile del grafico non fa nessuna stima;
* rinominare il foglio esterno aggiorna la ricetta;
* **Annulla** durante il calcolo lascia il progetto com'era, senza risultati parziali.

Un progetto salvato conserva la ricetta, non le stime: riaperto, ricalcola K + 1 stime con lo stesso seme e ottiene gli stessi fogli.

## Verifiche

`tests/data/multinomial_validation/` contiene i dati del pacchetto (44 righe di stima con tre fold, 7 righe esterne). `risultato_motore.py` scrive `risultato.json` dai fogli dei risultati e `verifica.py` lo confronta con `atteso.json`; lo scarto massimo è 2,8·10⁻¹⁶. `oracolo.R` stima gli stessi fold con `nnet::multinom` e le probabilità coincidono entro 2,2·10⁻⁸ (la tolleranza di convergenza di `nnet`). I test coprono anche predittori numerici, livelli testuali non ordinati, pareggi della classe prevista, classe assente in un fold, predittore numerico mancante, collinearità e separazione dentro un fold.

Il progetto di esempio `docs/examples/Validazione-multinomiale.alab` si apre con i due fogli e due analisi, ciascuna con il suo grafico collegato: la validazione incrociata sulla colonna Fold e la validazione sul foglio `valida`. Riaperto, fa quattro stime: quella principale, condivisa dalle due analisi, e una per ciascuno dei tre fold.

## Non incluso

Validazione incrociata ripetuta, bootstrap delle misure, AUC multiclasse, ricalibrazione del modello e scelta automatica dei predittori.
