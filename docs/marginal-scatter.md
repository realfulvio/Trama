# Dispersione con istogrammi marginali

La **dispersione con istogrammi marginali** affianca a un grafico a dispersione centrale (Y su X) due istogrammi esterni: la distribuzione di X sopra il pannello centrale, con ascisse condivise, e la distribuzione orizzontale di Y a destra, con ordinate condivise. Tutti e tre i pannelli condividono la stessa popolazione di coppie valide e permettono di rintracciare tutte le righe del foglio che compongono ciascuna barra.

## Dove si trova

* **Nuovo grafico…** / **Analizza…** → *Grafici* → **Dispersione con istogrammi marginali**
* **Inserisci → Grafici speciali → Dispersione con istogrammi marginali…**
* **Ricerca comandi** (`Ctrl+K`), cercando *marginali* o *dispersione*

Un progetto di esempio sintetico e riapribile è disponibile in [`Dispersione-istogrammi-marginali.alab`](examples/Dispersione-istogrammi-marginali.alab): include coppie valide, osservazioni coincidenti, valori mancanti e una cella esclusa.

## Dati

* **Colonna X** e **Colonna Y**: due colonne numeriche distinte del foglio dati.
* **ID riga (facoltativo)**: una colonna identificativa usata nelle tabelle delle classi, nell'elenco delle coppie, negli scarti e nel pannello di ispezione delle barre.

Tutti e tre i pannelli usano un'**unica popolazione di coppie valide `(X, Y)`**:

* Una cella **vuota** o **esclusa** su una sola coordinata elimina la coppia dalla dispersione e da entrambi gli istogrammi, registrandola in **Righe scartate** con il motivo (*Cella esclusa* oppure *Valore mancante*). I valori presenti sull'altra coordinata di una coppia scartata non estendono mai i limiti degli assi.
* **Testo non numerico** o **valori infiniti** (`inf`, `-inf`) in una cella inclusa bloccano il calcolo con un messaggio preciso che indica colonna, riga e valore. Se la cella è esclusa, la coppia viene invece scartata normalmente.
* In assenza di coppie valide non viene generata alcuna figura fittizia: Trama spiega il problema nel dialogo o nel messaggio di errore del foglio.

## Visualizzazione e classi

* **Numero di classi X** e **Numero di classi Y**: due controlli indipendenti tra **2** e **100** (valore iniziale **10**).
* **Scala marginali**: *Frequenze (conteggi)* oppure *Percentuali (%)*. Entrambe usano lo stesso identico raggruppamento in classi; la somma delle quote vale sempre `1` per ciascun asse.
* **Visibilità separata delle marginali**: è possibile attivare o nascondere indipendentemente l'istogramma superiore (X) e l'istogramma a destra (Y).
* **Stile dei punti e delle barre**: simbolo, dimensione e colore dei punti; colore e stile delle barre (*Piene*, *Solo contorno*, *Tratteggiate*).

### Regola di suddivisione in classi

Per ciascun asse si calcolano minimo (`lo`) e massimo (`hi`) sulla popolazione di coppie valide:

* Con `lo < hi` le `n` classi hanno larghezza uniforme con estremi `lo + (hi − lo) · i / n` (`i = 0, …, n`). L'estremo sinistro è compreso e quello destro è escluso (`[lo, hi)`), tranne l'ultima classe che è chiusa su entrambi gli estremi (`[lo, hi]`).
* Con valore costante (`lo == hi = v`) viene creata una sola classe `[v − 0,5, v + 0,5]` con quota `1`.
* Estremi molto grandi (dove `hi − lo` eccederebbe la precisione `float64`) o intervalli più stretti della risoluzione in virgola mobile sono gestiti senza perdere né duplicare alcun conteggio.

### Prestazioni e cache

* Cambiare il numero di classi di un solo asse invalida e ricalcola **solo quell'asse**, riusando popolazione e istogramma dell'altro asse.
* Cambiare scala (*Frequenze* / *Percentuali*), visibilità delle marginali o stile di punti e barre non ripete l'aggregazione.
* Oltre **10.000** coppie valide, il pannello di dispersione mostra un campione deterministico da 10.000 punti (conservando gli estremi) dichiarato nella nota a piè di figura e in **Impostazioni**. Istogrammi, tabelle, selezione delle barre ed esportazioni usano sempre **tutte** le coppie valide.

## Allineamento, zoom e interazione

* Gli assi numerici condivisi (X tra dispersione e istogramma superiore; Y tra dispersione e istogramma destro) mantengono limiti e allineamento al pixel logico dopo zoom, ripristino (*Adatta grafico*), ridimensionamento della finestra, cambio tema (chiaro/scuro) e composizione in layout.
* Durante lo zoom sul pannello centrale gli istogrammi restano riferiti a **tutte** le coppie incluse.
* **Selezione di una barra**: fai clic su una barra di X o Y nel canvas oppure selezionala da tastiera dal menu **Barra** sotto il grafico. I punti reali della barra vengono evidenziati nel pannello centrale e tutte le righe compaiono in ordine del foglio nella tabella sottostante, preservando l'identità anche per punti coincidenti.
* **Vai al foglio**: riporta alle righe reali nel foglio sorgente (seguendo eventuali riordinamenti). Se una riga è nascosta da un filtro di sola vista, Trama avvisa senza alterare l'analisi.
* **`Esc`** (oppure **Annulla selezione**) rimuove la selezione temporanea senza modificare le esclusioni o la selezione dati permanente.

## Risultati, export e persistenza

Le schede dei risultati contengono:

* **Classi X** e **Classi Y**: estremi (`Estremo inf.`, `Estremo sup.`), intervallo, frequenza `n`, `Quota`, `Percentuale (%)`, righe sorgenti ed eventuali ID con piena precisione numerica.
* **Coppie valide**: elenco completo con riga sorgente originale, ID facoltativo, coordinate e classi di appartenenza.
* **Righe scartate**: righe escluse o con coordinate mancanti e relativo motivo.
* **Impostazioni**: parametri della ricetta, conteggi, regola delle classi ed eventuale nota di campionamento solo grafico.

Il grafico si esporta in **PNG**, **SVG** (vettoriale) e **PDF** (anche con una marginale spenta) e si inserisce nei layout. Tutti i parametri sono salvati nella ricetta del progetto `.alab` e possono essere modificati alla riapertura.
