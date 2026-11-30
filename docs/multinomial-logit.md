# Regressione logistica multinomiale

**Analizza → Regressione logistica multinomiale…** (inglese: Analyze → Multinomial logistic regression…; si trova anche nell'elenco del dialogo di analisi, sotto *Regressione e curve*) stima, con la massima verosimiglianza, la probabilità che una riga appartenga a ciascuna di tre o più classi **senza un ordine statistico** (per esempio esito *stabile / migliorato / peggiorato*, tipo di guasto, reparto). Per classi ordinate usa **Regressione logistica ordinale**; per due classi, la regressione logistica binaria.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato è un'analisi come le altre: si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) insieme alla ricetta, si esporta in CSV e il grafico si esporta in PNG, SVG e PDF.

## Il modello

Con *J* classi e una classe di riferimento *r*, per ogni altra classe *j* il modello è

    ln [ P(classe j | x) / P(classe r | x) ] = β_j0 + β_j1·x1 + β_j2·x2 + …

cioè `P(j | x) = exp(η_j) / (1 + Σ exp(η_k))` con `η_r = 0`. I coefficienti sono quindi **confronti con la classe di riferimento**: cambiando il riferimento cambiano i coefficienti, non il modello. La verosimiglianza, le probabilità e le previsioni restano le stesse, e un coefficiente rispetto a un nuovo riferimento è la differenza dei vecchi (b(j contro r2) = b(j contro r) − b(r2 contro r)).

- **Predittori numerici** entrano come sono. **Predittori di testo**, e i numeri che si segnano *categorici*, entrano con un livello di riferimento e un termine per ogni altro livello (`Gruppo [Dose 'B']`).
- **Solo intercetta**: il modello senza predittori. Le probabilità sono le frequenze osservate (entro 1e-8) e non c'è test del rapporto di verosimiglianza.
- L'**ordine delle classi** serve solo alla presentazione e ai pareggi (a parità di probabilità vince la classe che viene prima); non entra nella verosimiglianza. Il **riferimento** decide la parametrizzazione e non segue l'ordine.

## Il dialogo

Quattro pagine; **Invio** esegue, **Esc** annulla, **Tab** attraversa ogni tabella e ogni casella (nelle tabelle le frecce cambiano riga e la barra spaziatrice spunta). Il dialogo sta in 1024×768 e a 150%.

1. **Dati.** La *Risposta* (le classi) e una tabella con una riga per colonna: *Predittori* (spunta) e *Categorico*. Le colonne di testo sono sempre categoriche. La risposta non può essere un predittore. Alla prima apertura il dialogo propone la prima colonna di testo con 3–20 valori distinti.
2. **Modello.** *Classe di riferimento*, *Ordine delle classi* (Su / Giù / Ripristina, o Alt+↑ / Alt+↓), *Livelli di riferimento* (uno per ogni predittore categorico), *Solo intercetta* e *Livello di confidenza (%)* (virgola o punto).
3. **Predizione.** Il foglio a cui applicare il modello (un altro foglio dati del progetto) e, per ogni predittore, la colonna di quel foglio da cui leggerlo. **Le colonne con lo stesso nome sono abbinate subito e si vedono prima di eseguire**; le altre restano «(scegli una colonna)» e l'analisi non parte finché non le scegli. Nulla viene indovinato oltre al nome uguale.
4. **Grafico.** *Mostra grafico*, il *predittore continuo* sull'asse X e il valore a cui tenere fermi gli altri. Un campo lasciato vuoto usa il valore di default, scritto in grigio nel campo: la **media** sulle righe usate per un predittore numerico, il **livello di riferimento** per uno categorico.

Un errore riporta il dialogo sulla pagina e sul campo giusti (per esempio le colonne di Predizione, il livello di confidenza), con il messaggio sotto il titolo. I controlli che non richiedono una stima (colonne, livelli, classi, foglio di predizione, riferimento) avvengono prima del calcolo.

## Righe usate, escluse e incomplete

Per ogni riga contano soltanto le colonne scelte (risposta e predittori):

- **esclusa**: almeno una di quelle celle è esclusa con il comando del foglio (*Modifica → Escludi*);
- **incompleta**: manca la risposta o un predittore (e la riga non è esclusa);
- **usata**: tutto il resto.

Le tre quantità compaiono in *Adattamento del modello* (`Righe usate`, `Righe escluse`, `Righe incomplete`). Il livello o la classe che, dopo le esclusioni, non compare più nelle righe usate esce dal modello: se è il livello di riferimento, o se resta un solo livello, il dialogo lo dice sul campo giusto (*Livelli di riferimento*, *Predittori*).

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Coefficienti** | per ogni classe diversa dal riferimento e per ogni termine: Stima, ES, z, p (a due code), intervallo di Wald, exp(β) con il suo intervallo |
| **Adattamento del modello** | classe di riferimento, righe usate / escluse / incomplete, parametri, log-verosimiglianza, log-verosimiglianza nulla (solo intercetta), chi-quadro LR, gdl = (termini − 1)·(J − 1), p, AIC, BIC, R² di McFadden, iterazioni |
| **Classi** | posizione, ruolo (Riferimento / Classe), righe e proporzione di ciascuna |
| **Predittori** | tipo, livello di riferimento, livelli e termini |
| **Matrice di confusione** | osservate (righe) per previste (colonne), nell'ordine delle classi |
| **Misure di adattamento** | accuratezza, log-loss media, Brier multiclasse (media sulle righe della somma dei quadrati degli errori su tutte le classi) |
| **Probabilità stimate** | per ogni riga usata: riga d'origine, osservata, prevista e una probabilità per classe (somma 1 entro 1e-12) |
| **Associazione delle colonne**, **Previsioni** | con un foglio di predizione, vedi sotto |
| **Profilo del grafico**, **Dati delle curve** | con il grafico, vedi sotto |

Con *Solo intercetta* il test LR, i suoi gdl e il p restano vuoti. A schermo e nei file ci sono **tutte le cifre**: la precisione non viene arrotondata per la presentazione.

## Applicare il modello a un altro foglio

Scegli il foglio in *Predizione*. La tabella **Previsioni** ha una riga per ogni riga del foglio con dati (le righe del tutto vuote si saltano), con il numero di riga d'origine, la classe prevista, una probabilità per classe e un **Motivo**:

- una riga **incompleta** (manca un predittore) o con una cella esclusa non riceve nessuna previsione e il motivo dice la colonna;
- un **livello mai visto in stima** (`Mai osservato`) non riceve nessuna previsione e il motivo dice colonna e valore;
- un predittore numerico con testo o numero non finito, idem.

Che cosa si ricalcola e che cosa no:

| Cambia | Effetto |
| --- | --- |
| una cella del foglio di **predizione** | si rifanno solo le previsioni: **il modello adattato è riusato** (nessuna nuova stima) |
| una cella, un'esclusione o una riga del foglio di **stima** | il modello viene stimato di nuovo, con il normale ricalcolo dei risultati |
| Annulla / Ripeti | tornano i risultati di prima; una stima già fatta per gli stessi dati non si ripete |
| riaprire un progetto | i risultati si ricalcolano all'apertura del risultato |
| il grafico: aprirlo, ridisegnarlo (dimensioni, tema), esportarlo (PNG, SVG, PDF) o esportare una tabella (CSV) | usano il risultato: **nessuna nuova stima** |

Il foglio di predizione non può essere quello dell'analisi. Se il foglio scelto non esiste più, il risultato dice di collegarne un altro e il dialogo lo mostra come «(mancante)» senza sceglierne uno al posto tuo. Rinominare un foglio nel progetto aggiorna la ricetta.

## Il grafico

Un grafico delle **probabilità previste** (0–1 sull'asse Y) per un predittore continuo: una curva per classe, nell'ordine delle classi, con gli altri predittori fermi ai valori mostrati in *Profilo del grafico*: valore, ruolo (*Asse X* / *Fisso*) e origine (*Default* / *Ricetta*). L'intervallo dell'asse X è quello osservato nelle righe usate; *Dati delle curve* contiene i 201 punti, e in ogni riga le probabilità sommano 1.

Il grafico compare nel navigatore dei grafici e si ridisegna senza rifare la stima. La legenda sta fuori dall'area dei dati; la finestra stretta (650 × 470) la mostra intera, con la barra di scorrimento del grafico se serve. Le scelte del profilo stanno nella ricetta e sopravvivono a salva / chiudi / riapri.

## Errori che si vedono sul campo giusto

Messaggi, in italiano e in inglese, scritti in modo che dicano che cosa correggere:

- meno di 3 classi tra le righe complete, più di 20 classi, più di 16 predittori, più di 600 coefficienti, più di 500.000 righe usate (limiti volutamente espliciti);
- un termine **costante** fra le righe usate, o una **combinazione di altri termini** (rango incompleto: il messaggio nomina il primo termine dipendente, per esempio `Doppio`);
- **separazione** completa o quasi completa: le stime di un termine per una classe crescono senza limite, il messaggio nomina termine e classe. Le ricette di `collineare.csv` e `separazione.csv` non producono mai un risultato che sembri riuscito;
- **troppe poche righe** per i parametri, matrice d'informazione singolare, mancata convergenza, valori fuori dall'intervallo supportato;
- l'utente che preme Annulla durante il calcolo: nessun risultato parziale, nessuna nuova tabella; il risultato precedente resta com'era.

Una classe con caratteri particolari (`x / y`, `Esito $3`, `µ incerto`, `Dose 'B'`) resta scritta com'è, nelle tabelle, nel grafico, nei CSV e nella ricetta.

## Verifiche

- **Oracolo.** `tests/data/multinomial_logit/` contiene i dati di prova, le tabelle attese e `oracolo.R` (R 4.6.2, nnet 7.3.21), scritte senza arrotondamenti di presentazione. Per rigenerarle: `LC_ALL=C.UTF-8 Rscript tests/data/multinomial_logit/oracolo.R /tmp/attesi` (serve un locale UTF-8, per `µ incerto`); rieseguito con R 4.3.3 e nnet 7.3.19 dà le stesse tabelle entro 2e-13. `tests/test_multinomial_logit.py` confronta classe per classe e termine per termine entro le tolleranze della consegna: β, ES e probabilità 5e-5; z, p e intervallo di Wald 2e-4; exp(β) e limiti 5e-4; log-verosimiglianza, LR, AIC e BIC 1e-5; log-loss, Brier e McFadden 5e-5; conteggi e gdl esatti; somma delle probabilità entro 1e-12; solo intercetta entro 1e-8 dalle frequenze.
- **Stima indipendente.** Gli stessi dati stimati con `statsmodels.MNLogit` danno lo stesso modello. Gli scarti massimi dall'oracolo sono molto sotto le tolleranze (il peggiore, z, è 5,5e-7 contro 2e-4).
- **Qt.** `tests/test_qt_multinomial.py` (offscreen): dialogo, tastiera, tema chiaro/scuro, 1024×768, 1600×1000 e 150%, errori sui campi, riferimento e ordine, previsione senza nuova stima, salva / riapri, Annulla / Ripeti, annulla, esportazioni, legenda in finestra stretta, italiano.
- **Prestazioni.** `python tests/bench_multinomial.py` (50.000 righe, 4 classi, 6 predittori: 4 continui e 2 categorici, 30 parametri; Xeon 2,10 GHz, 4 CPU logiche, 15,7 GB; la stima è una sola per esecuzione, in un processo solo). Tempi migliori su 3 esecuzioni: controlli e matrice di progetto 0,14 s, **stima 0,15 s**, tabelle delle righe di stima 0,15 s, **previsione di un foglio da 50.000 righe 0,28 s**, curve del grafico 1 ms. Esecuzione completa: 0,32 s senza foglio di predizione, 0,61 s con previsione e grafico, **0,47 s con 0 stime** quando cambia solo il foglio di predizione. Memoria massima del processo 256 MB (208 MB prima del primo calcolo). Nel dialogo, con 50.000 righe, aprire costa 0,09 s e spuntare un predittore categorico 0,18–0,35 s (ricalcola classi e livelli).

```
python -m unittest tests.test_multinomial_logit tests.test_qt_multinomial
```

## Limiti

- Windows non è stato provato a 100% e 150% con mouse e tastiera nativi: i controlli a 150% usano lo schermo emulato di Qt (offscreen, 144 dpi).
- La stima è nel processo dell'applicazione (nessun processo di calcolo separato, perché la cache del modello adattato vive lì).
- Non c'è selezione automatica di predittori né regolarizzazione: la separazione si segnala, non si corregge.
