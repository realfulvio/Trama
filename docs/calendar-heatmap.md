# Mappa di calore a calendario

La **mappa di calore a calendario** colora i giorni di un intervallo di date secondo un valore giornaliero. Ogni anno civile ha un pannello: le righe sono i giorni della settimana (lunedì in alto), le colonne le settimane, e una linea separa i mesi. Serve a vedere a colpo d'occhio stagionalità, giorni della settimana anomali, buchi nelle misure.

## Dove si trova

* **Analizza → Grafici** (`Ctrl+G`) → *Grafici* → **Mappa di calore a calendario**, subito dopo *Mappa di calore*
* **Inserisci → Mappa di calore a calendario…**
* **Ricerca comandi** (`Ctrl+K`), scrivendo *calendario*

Un progetto di esempio riapribile è in [`Mappa-calendario.alab`](examples/Mappa-calendario.alab): contiene i dati di prova del collaudo e due anni di saldo giornaliero sintetico con valori positivi e negativi.

## Dati

* **Date**: la colonna con le date. Vanno bene le date native del foglio e il testo `AAAA-MM-GG`. Altre scritture (`01/02/2024`, `2024-2-1`, `20240201`) non vengono interpretate: la riga finisce in **Righe scartate** come *Data non valida*. Lo stesso vale per date inesistenti come `2024-02-30`. Una data nativa con ora vale per il giorno indicato, senza conversioni di fuso orario; il testo con ora (`2024-01-01 10:00`) invece non è accettato.
* **Valori**: la colonna numerica. Il testo numerico con la virgola decimale è accettato.
* **Etichetta di riga (facoltativa)**: una colonna che identifica le righe nella barra di lettura, nella tabella **Giorni** e in **Righe scartate**.
* **Primo giorno** e **Ultimo giorno**: l'intervallo, estremi compresi, in formato `AAAA-MM-GG`. Lasciati vuoti valgono la prima e l'ultima data valida. Un intervallo vuoto o che tocca più di **5 anni civili** viene rifiutato nel dialogo, prima di disegnare, con il messaggio sul campo *Ultimo giorno*.

Ogni riga che non entra nel calendario è elencata in **Righe scartate** con la riga sorgente, l'etichetta, la data e il valore come scritti nel foglio, la colonna e il motivo. I motivi, in ordine di precedenza: *Cella esclusa*, *Data mancante*, *Data non valida*, *Fuori dall'intervallo*, *Valore mancante*, *Valore non numerico*, *Valore non finito*. Un foglio senza alcuna data valida dà un errore sul campo *Date*.

## Visualizzazione

* **Valore di un giorno con più righe**: *Somma*, *Media* o *Conteggio* dei valori finiti del giorno. La somma è calcolata in modo esatto (somma compensata) e la media è la somma divisa per N. Cambiare questa scelta, la tavolozza o l'etichetta della barra non ricalcola l'aggregazione.
* **Tavolozza per valori di un solo segno**: Viridis, Blues, Magma o Greys. Se nell'intervallo ci sono valori sia positivi sia negativi, la scala diventa divergente blu–rosso centrata sullo zero, con lo stesso limite ai due lati.
* **Etichetta della barra colore (unità)**: il testo sotto la barra colore, per esempio `kWh`. Vuota, vale *Somma di Valore* (o *Media*, *Conteggio*).

Nel grafico restano sempre distinguibili:

* lo **zero**, che è un valore e prende il suo colore;
* i **giorni senza dati**, grigi e tratteggiati;
* i giorni dell'anno **fuori dall'intervallo**, bianchi con il solo bordo;
* le caselle prima del 1° gennaio e dopo il 31 dicembre, vuote.

Il 29 febbraio compare una volta sola. Il 31 dicembre e il 1° gennaio stanno in pannelli diversi anche quando cadono nella stessa settimana.

## Lettura dei giorni e righe del foglio

* Passa il puntatore su un giorno per leggere data, giorno della settimana, valore, N e le prime righe sorgenti.
* Fai clic su un giorno, oppure fai clic sul grafico e usa la tastiera: `Su`/`Giù` un giorno, `Sinistra`/`Destra` una settimana, `Home`/`Fine` il primo e l'ultimo giorno, `Esc` toglie la selezione. La barra sotto il grafico riporta il giorno scelto ed è letta anche dagli screen reader.
* `Invio`, doppio clic o **Mostra righe nel foglio** selezionano nel foglio dati le righe del giorno: la riga sola se è una, tutte le righe del giorno se sono più di una. Le righe vengono ritrovate per identità, quindi funziona anche dopo aver riordinato il foglio. Le righe nascoste dal filtro righe non vengono selezionate e il messaggio lo segnala. Se il foglio è cambiato dopo il calcolo, il messaggio chiede di ricalcolare.
* Nella scheda **Giorni** dei risultati, la riga corrente seleziona lo stesso giorno; doppio clic o **Mostra righe nel foglio** portano alle righe.
* Dopo un ricalcolo (cambio di opzioni, esclusione, Annulla/Ripeti) il giorno selezionato resta lo stesso, se è ancora nell'intervallo.

Il riquadro di selezione non finisce negli export né nei layout e non viene salvato nel progetto.

## Risultati

* **Giorni**: una riga per ogni giorno dell'intervallo, con data, giorno della settimana, valore mostrato, Somma, Media, N, righe sorgenti ed etichette. I giorni senza dati hanno N = 0 e i valori vuoti. Tutte le cifre sono conservate: la copia con `Ctrl+C` porta i numeri memorizzati, non quelli formattati.
* **Righe scartate**: vedi sopra.
* **Impostazioni**: colonne, intervallo, valore giornaliero, scala colore, conteggi delle righe usate e scartate per motivo.

## Export, layout e progetto

Il grafico si esporta in PNG, SVG e PDF. In SVG e PDF celle, barra colore e testi restano vettoriali. Si può mettere in un layout come gli altri grafici. Il progetto `.alab` salva la ricetta (colonne, intervallo, scelte di visualizzazione): alla riapertura il calendario viene ricalcolato dai dati del foglio.

## Limiti

* Massimo 5 anni civili per calendario.
* Nessun fuso orario: una data con ora vale per il giorno scritto.
* Le date in altri formati vanno convertite prima, per esempio con una colonna calcolata, in modo che `AAAA-MM-GG` non sia mai ambiguo.
