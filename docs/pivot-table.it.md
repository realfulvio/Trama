# Tabella pivot

Scegli **Analisi → Tabella pivot…** (nella finestra delle analisi è sotto **Elaborazione dei dati**, dopo Rimodella lungo e largo) per riassumere un foglio secondo da una a tre chiavi in riga e, se serve, una chiave in colonna: conteggi, somme, medie, mediane, DS, minimi e massimi di colonne numeriche, con i totali.

Il risultato è un'analisi come le altre. Si ricalcola quando cambia il foglio (modifiche, esclusioni, ordinamenti, Annulla e Ripeti), si esporta in CSV, si apre con **Analizza questo risultato…** (collegamento vivo) o si copia in un foglio con **Usa risultato come dati**. Ogni cella può mostrare le righe del foglio da cui viene. Il foglio di lavoro non viene mai modificato.

## Un esempio

`docs/examples/Pivot-table.alab` contiene il foglio `vendite` (sorgente `tests/data/pivot_table/dati/vendite.csv`): 12 righe con ID, Filiale, Visita e Importo. Fra le filiali ce n'è una che si chiama `001` e una che si chiama `Totale`; fra le visite c'è il testo `Livello mancante`; R10 non ha la visita, R11 non ha la filiale, R03 e R09 non hanno l'importo. Il progetto ha due tabelle pivot: chiave in riga Filiale, chiave in colonna Visita, le misure Rows (conteggio righe), N, Sum, Mean e SD di Importo, riga e colonna dei totali. La prima omette le righe con una chiave mancante, la seconda le include come livello mancante.

Con le chiavi mancanti omesse (R10 e R11 sono elencate in Righe omesse):

| Filiale | Rows · A | N · A | Sum · A | Mean · A | SD · A | Rows · [Totale] | Sum · [Totale] | Mean · [Totale] |
|---|---|---|---|---|---|---|---|---|
| Nord | 3 | 2 | 6 | 3 | 1.4142135623730951 | 4 | 26 | 8.666666666666666 |
| 001 | 1 | 1 | 11 | 11 | | 3 | 19 | 6.333333333333333 |
| Totale | 1 | 1 | 9 | 9 | | 3 | 21 | 10.5 |
| [Totale] | 5 | 4 | 26 | 6.5 | 4.203173404306164 | 10 | 66 | 8.25 |

Nord × A ha tre righe (R01, R02, R03) ma solo due importi: Rows vale 3, N vale 2, la somma 6 e la media 3. Il totale generale è 66. Con il livello mancante incluso sale a 92: R10 (Nord, senza visita, 10) va in Nord × [Livello mancante] e R11 (senza filiale, A, 16) in una riga [Livello mancante].

La filiale che si chiama `Totale` resta una filiale: la riga dei totali è `[Totale]` (`[Total]` in inglese) e ha un'identità sua. Anche il testo `Livello mancante` ha una colonna sua, accanto a `[Livello mancante]`.

`tests/data/pivot_table/atteso.json` contiene tre casi (chiavi mancanti omesse, chiavi mancanti incluse, e chiavi che sono il numero 1, il testo "1" e il testo "001"), calcolati da `oracolo.py` in Python semplice. `verifica.py` li confronta con i record scritti da `tests/pivot_table_adapter.py` a partire dal motore, e da `trama_qt/pivot_table_smoke.py` a partire dalla finestra: lì i numeri vengono dai fogli esportati in CSV e gli elenchi di righe dalla finestra **Mostra righe di origine…** di ogni cella.

## Chiavi

Pagina **Chiavi**:

| Campo | Significato |
|---|---|
| Chiavi in riga | Da una a tre colonne, spuntate nell'elenco e usate dall'alto in basso (le frecce spostano la colonna corrente). Il risultato ha una riga per ogni combinazione presente. |
| Chiave in colonna | Facoltativa. Ogni livello diventa un gruppo di colonne, una per misura. Una colonna non può essere insieme chiave in riga e chiave in colonna. |
| Chiavi mancanti | **Ometti e segnala** (predefinito): una riga con una chiave vuota resta fuori ed è elencata in Righe omesse con la chiave che manca. **Includi come livello mancante**: il vuoto diventa il livello `[Livello mancante]`. |
| Riga dei totali, Colonna dei totali | Un'ultima riga e un ultimo gruppo di colonne con i totali. La colonna dei totali richiede una chiave in colonna. |

I livelli conservano il tipo. Il numero 1 e 1,0 sono lo stesso livello; il numero 1, il testo "1" e il testo "001" sono tre livelli; "001" mantiene gli zeri iniziali. Quando due livelli mostrerebbero lo stesso testo, quello di testo compare fra virgolette (`"1"`); lo stesso vale per un livello che sembrerebbe un'etichetta riservata (`[Totale]`, `[Livello mancante]` e le forme inglesi). I fogli Righe e Colonne riportano tipo (Numero, Testo, Logico, Data, Mancante, Totale), valore memorizzato ed etichetta di ogni livello.

I livelli seguono l'ordine di prima comparsa nel foglio. Se la colonna ha un ordine delle categorie (**Cambia → Ordine categorie…**) vale quello, e i livelli che non vi compaiono seguono in ordine di comparsa. Con due o tre chiavi in riga, le righe seguono la prima comparsa di ogni combinazione.

Una riga vuota in tutte le colonne scelte viene saltata e contata in Impostazioni.

## Misure

Pagina **Misure**: una riga per misura, nell'ordine del risultato.

| Campo | Significato |
|---|---|
| Statistica | Conteggio righe, N (numerici), Somma, Media, Mediana, DS campionaria, Minimo, Massimo. |
| Colonna | La colonna misurata. Il conteggio righe non ne ha. |
| Nome nel risultato | Il nome della misura nei titoli delle colonne. Viene proposto da statistica e colonna (Righe, Media di Importo) finché non ne scrivi uno. I nomi devono essere unici: un doppione viene rifiutato sul suo campo prima del calcolo. |

**Aggiungi misura** aggiunge una riga; le frecce la spostano su o giù, × la toglie (resta sempre almeno una misura). La stessa colonna può avere più statistiche.

Il conteggio righe conta le righe con chiavi valide nella cella. Le altre statistiche usano solo numeri finiti: un valore vuoto, escluso, di testo, logico o non finito (NaN, ±∞) non conta in N né in alcuna statistica. Con N = 0 le statistiche restano vuote; la DS richiede due valori. Una combinazione che non compare ha conteggio righe 0, N 0 e statistiche vuote.

I totali si calcolano dalle righe sottostanti, non dalle statistiche delle celle: la media di un totale è la media di tutti i suoi valori, e la sua DS non è una combinazione delle DS delle celle.

## Calcolo

Somma e media usano somme arrotondate esattamente (`math.fsum`): l'ordine delle righe non le cambia. La DS è quella campionaria (n − 1), con una formula a due passate compensata. La mediana di un numero pari di valori è la media dei due valori centrali, come la calcola `numpy.median`; quando entrambi superano metà del massimo numero in virgola mobile si sommano le due metà invece di andare in overflow.

## Anteprima e limiti

La pagina **Anteprima** mostra le dimensioni del risultato, le righe usate e omesse e le prime 25 righe e 12 colonne. Si aggiorna mentre cambi la ricetta; se la ricetta non può andare, dice perché.

Prima di costruire qualsiasi tabella si contano chiavi e livelli e si controllano le dimensioni: al massimo 512 colonne e 2.000.000 di celle (i limiti di un foglio), una mappa di origine di al massimo 666.666 righe e al massimo 60.000.000 di valori visitati dal calcolo. Una ricetta oltre un limite viene rifiutata nella finestra, con la dimensione che avrebbe; non si alloca nulla. Interrompere un calcolo in corso lascia il risultato precedente com'era.

## Risultati

- **Tabella pivot**: le colonne chiave, poi per ogni misura una colonna per livello in colonna (e il totale). I titoli sono `nome · livello`; se due titoli coincidono, il secondo prende ` (2)`.
- **Righe**: per ogni riga del risultato e ogni colonna chiave, tipo, valore memorizzato ed etichetta del livello.
- **Colonne**: per ogni colonna del risultato titolo, ruolo (chiave in riga o misura), nome della misura, statistica, colonna misurata e tipo, valore ed etichetta del suo livello.
- **Mappa di origine**: per ogni riga di origine usata, la riga del foglio, la riga del risultato e il livello in colonna.
- **Righe omesse**: la riga del foglio e il motivo (la chiave che manca).
- **Impostazioni**: la ricetta, le righe usate, omesse e saltate, i valori esclusi e le dimensioni del risultato.

Ogni numero si vede e si copia con tutte le cifre memorizzate.

**Usa risultato come dati** copia la tabella memorizzata, come per ogni analisi: il nuovo foglio si chiama `Pivot table` e conserva le etichette memorizzate (`[Total]`, `[Missing level]`) qualunque sia la lingua della finestra.

## Righe di origine di una cella

Seleziona una cella del foglio Tabella pivot e scegli **Mostra righe di origine…** (dal menu della cella o dal pulsante sopra i risultati, oppure premi Invio; il doppio clic fa lo stesso). La finestra elenca i record della cella con la riga attuale nel foglio, lo stato, le chiavi e il valore usato.

- Una cella di conteggio righe elenca le righe contate; una cella di un'altra statistica elenca le righe il cui valore è stato usato, e dice quante righe della cella non ne hanno dato.
- Una cella chiave elenca tutte le righe della sua riga del risultato.
- Un totale elenca l'unione delle righe delle sue celle.

Le righe si ritrovano per identità, non per posizione. Dopo un ordinamento o uno spostamento di righe la finestra le mostra alla nuova riga ("spostata dalla riga 3"). Una riga cancellata compare come non più nel foglio e **Vai alla riga di origine** non seleziona niente al suo posto. **Vai alla riga di origine** (o Invio, o il doppio clic) seleziona la riga nel foglio.

## Modifiche, salvataggio, collegamenti

Modificare, escludere o ordinare il foglio ricalcola la tabella pivot una volta; Annulla e Ripeti fanno lo stesso. Un progetto `.alab` conserva la ricetta e le righe di ogni cella. Un'analisi collegata alla tabella pivot (per esempio le statistiche descrittive di una colonna dei totali) segue i suoi ricalcoli.

Su 50.000 righe con tre chiavi in riga (5 × 40 × 25 livelli), una chiave in colonna con 10 livelli e sei statistiche (conteggio righe, N, somma, media, mediana, DS) con i totali, `tests/bench_pivot_table.py` misura il controllo prima del calcolo in circa 0,14 s, l'anteprima in circa 0,15 s, il calcolo (5.001 righe × 69 colonne) in circa 0,45 s e 13 MiB di memoria Python, e le righe di origine del totale generale (48.934 record) in meno di un millisecondo; rifiutare le stesse righe con ID come chiave (3.350.067 celle) richiede circa 0,2 s e non alloca alcun risultato. Nella finestra, il dialogo con l'anteprima, il calcolo, una modifica con il suo ricalcolo e il suo Annulla stanno ciascuno sotto 1,5 s.

## Non incluso

Campi calcolati e formule fra misure, percentuali di riga, di colonna o del totale, più di una chiave in colonna, subtotali per le chiavi esterne, raggruppamento di date o numeri in classi, statistiche pesate.
