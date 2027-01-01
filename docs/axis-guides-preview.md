# Anteprima interattiva di linee e fasce di riferimento

Dalla versione 0.164 le due finestre già esistenti **Tacche e griglie aggiuntive…** e **Fasce sugli assi…**
(Formato grafico → Riferimenti) mostrano un'anteprima interattiva del grafico. Non è un nuovo editor nella
finestra principale: si continua a modificare il formato del grafico e a confermarlo con **Applica**.

![Anteprima con linea di riferimento e fascia](media/axis-guides-preview/preview.png)

## Disposizione e accessibilità

- L'anteprima occupa l'area più grande possibile; l'elenco, i pulsanti **Aggiungi… / Modifica… / Duplica /
  Elimina**, i campi numerici e **Applica / Annulla** restano sempre visibili.
- In una finestra larga l'anteprima è affiancata all'elenco; se lo spazio non basta viene impilata sotto.
  A 1024×768 e con ridimensionamento del 150% i controlli restano raggiungibili e leggibili.
- Il tema (chiaro/scuro) si applica alle cornici e ai controlli; il grafico conserva i propri colori.
- `Tab`/`Shift+Tab` seguono l'ordine elenco → campo valore → anteprima → pulsanti dell'elenco → Applica →
  Annulla. `F1` apre la finestra dei collegamenti quando il dialogo è aperto.
- L'anteprima ha nome e descrizione accessibili; in basso una riga mostra il suggerimento o il valore in
  modifica, e un banner informativo segnala i limiti dell'anteprima (non sono errori).

## Interazione

- **Selezione**: da elenco o con un clic su una linea/fascia nell'anteprima. Se più oggetti si sovrappongono
  resta attivo quello selezionato; per cambiare bersaglio si usa l'elenco. Un clic sullo sfondo non cambia la
  selezione.
- **Linee**: una linea Y si trascina in verticale, una linea X in orizzontale; il valore segue il puntatore
  senza salti al primo movimento.
- **Fasce**: due maniglie spostano i singoli bordi (l'altro bordo resta fisso e vale sempre
  `inferiore < superiore`); il corpo trascina la fascia conservando la larghezza nella scala trasformata:
  differenza costante sugli assi lineari, rapporto costante sugli assi logaritmici.
- **Aggancio**: i movimenti usano pixel logici (tengono conto del rapporto del dispositivo). Un clic senza
  spostamento lascia invariati i valori memorizzati e le cifre visualizzate.
- **Tastiera**: con l'anteprima attiva le frecce spostano l'oggetto selezionato (o la maniglia attiva) di un
  pixel logico; `Shift` più freccia di dieci pixel. `Esc` annulla il gesto in corso senza chiudere il dialogo.
- **Interruzione**: se il puntatore esce dall'anteprima, la finestra perde il focus o il bersaglio viene
  perso, il gesto viene annullato e i valori iniziali ripristinati.
- **Valori**: durante il gesto una bolla e la riga di stato mostrano il valore corrente. I campi numerici
  accettano sia la virgola sia il punto e conservano la piena precisione (nessuna quantizzazione passando
  dall'elenco ai campi: ad esempio `1.0000000000000002` o `5e-324` restano esatti). Un valore non valido
  mostra un errore locale, non modifica il record e blocca **Applica** finché non viene corretto.

## Assi, scale e casi limite

- **Assi lineari, invertiti e logaritmici**: posizione e trascinamento usano la trasformazione effettiva del
  grafico (compreso il verso invertito). Su un asse logaritmico il corpo di una fascia conserva il rapporto
  tra i bordi.
- **Asse secondario destro**: viene mostrato nell'anteprima; guide e fasce si riferiscono sempre all'asse
  primario. Un banner informativo lo ricorda.
- **Assi spezzati**: l'anteprima è schematica, senza interruzioni; le posizioni seguono l'asse dati completo
  e il trascinamento resta possibile su quella scala. Il banner informativo dichiara il limite.
- **Assi categoriali**: l'asse X categoriale non supporta guide o fasce; l'asse Y numerico resta utilizzabile
  e l'anteprima mostra barre/punti e categorie. Il messaggio esistente spiega quale asse è disponibile.
- **Scala probabilistica o viste non native**: l'anteprima mostra un segnaposto o solo ciò che è
  riproducibile; l'editor numerico e i messaggi esistenti restano disponibili.
- **Limiti dichiarati dell'anteprima**: è un'anteprima semplificata, non una seconda figura pubblicata.
  Serie molto lunghe vengono campionate una sola volta (il banner riporta quante); alcuni elementi del
  disegno non riproducibili (annotation con trasformazioni particolari, patch non rettangolari, immagini)
  sono omessi e dichiarati nel banner. Guide, fasce ed etichette sono disegnate sopra l'immagine acquisita
  con gli stessi colori, tratti, alfa, retini e visibilità; l'ordine z rispetto ai dati è approssimato.
  Il grafico pubblicato non viene modificato dall'anteprima. Le tacche e le etichette degli assi vengono
  acquisite al momento dell'apertura: ridimensionando l'anteprima non si ricalcola la densità delle tacche.

## Isolamento e transazioni

- All'apertura del dialogo i dati già disegnati e la trasformazione vengono acquisiti una sola volta; il
  trascinamento aggiorna solo la bozza e ridisegna sovrapposizioni leggere, senza rilanciare l'analisi né
  ridisegnare l'intero grafico. Serie, assi, titolo, legenda e figura pubblicata restano invariati.
- **Annulla** o la **X** del sotto-dialogo ripristinano l'ultima bozza del formato.
- **Annulla** o la **X** di Formato grafico lasciano progetto e cronologia invariati anche dopo più conferme
  interne.
- **Applica** nel formato esterno produce **una sola** operazione di modifica, con **Annulla** e **Ripeti**;
  non vengono ricalcolati i risultati statistici. Gli ID di guida e fascia, gli altri attributi dello stile
  e gli artisti esportati in PNG/SVG/PDF restano gli stessi.

## Esempio

Aprire `docs/examples/Anteprima-guide-e-fasce.alab`, selezionare il grafico **Andamento** e aprire
Formato grafico → Riferimenti → **Tacche e griglie aggiuntive…** oppure **Fasce sugli assi…**.
L'esempio contiene una guida Y «Soglia» e una fascia X; si possono trascinare, modificare con i campi,
annullare con Esc e confermare con Applica.

## Verifica

- Test dedicati: `tests/test_axis_guides_preview.py` (trasformazioni, acquisizione, gesti, rendering,
  DPR, assi spezzati/secondari/categorie) e `tests/test_qt_axis_guides_preview.py` (finestre, campi, focus,
  F1, transazioni, 100 aperture, esempio).
- La suite ufficiale e i nuovi moduli si eseguono con `avvia-verifiche.py` dalla radice del progetto.
- Prestazioni misurate su 50.000 righe × 8 serie (vedi `RAPPORTO.md`): apertura del dialogo circa 0,29 s
  (prima apertura a freddo 0,29 s, mediana di tre prove), ridisegno su ridimensionamento circa 0,07 s,
  spostamento circa 1,3 ms per passo, senza lavoro proporzionale alle righe; 100 aperture/chiusure circa
  6,7 s senza dialoghi, anteprime, figure o timer residui.

Vedi anche lo schema completo di guide e fasce in [axis-guides.md](axis-guides.md).
