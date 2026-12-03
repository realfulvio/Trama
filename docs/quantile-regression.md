# Regressione quantile

**Analizza → Regressione quantile…** (inglese: Analyze → Quantile regression…; nell'elenco del dialogo di analisi sta sotto *Regressione e curve*, dopo la regressione multipla e la binomiale negativa) stima come cambia un **quantile** della risposta, per esempio la mediana o il 90° percentile, in funzione dei predittori. Si usa quando interessa una parte della distribuzione e non la media, o quando la variabilità cambia con i predittori o ci sono valori anomali.

La funzione è disponibile nell'interfaccia Classica Qt. Il risultato si ricalcola quando cambia il foglio, si salva nel progetto (`.alab`) con la ricetta, le tabelle si esportano in CSV e il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Regressione-quantile.alab`.

## Il modello

Per ogni quantile τ (0 < τ < 1) i coefficienti minimizzano, separatamente, la perdita di Koenker e Bassett

    L_τ(b) = Σ ρ_τ(y_i − x_i'b),   ρ_τ(u) = τ·u se u ≥ 0,  (τ − 1)·u se u < 0

Il problema è un programma lineare: Trama risolve il suo duale con HiGHS (simplesso duale sotto 5.000 righe, punto interno con crossover da 5.000 righe in su), senza mai costruire matrici *n*×*n*. I coefficienti sono nelle unità del foglio. Con τ = 0,5 è la regressione mediana (minimi scarti assoluti).

- **Risposta** numerica.
- Fino a **8 predittori**, numerici o categorici, e fino a **24 coefficienti** compresa l'intercetta. I predittori di testo, e i numeri segnati *categorici*, entrano con un **livello di riferimento** scelto e salvato nella ricetta, e un termine per ogni altro livello (`Dose $ [B]`).
- **Solo intercetta**: si stimano i quantili della sola risposta.
- Da **1 a 5 quantili** distinti nella stessa ricetta, mostrati sempre in ordine crescente. Ogni quantile è stimato a parte.

**Minimo non unico.** Con pochi dati, o con valori ripetuti, più vettori di coefficienti possono avere la stessa perdita minima (per esempio la mediana di 1, 2, 5, 9 è qualunque valore tra 2 e 5). Trama tiene sempre un vertice deterministico della soluzione e lo dice: colonna *Soluzione* = *Non unica* e una nota. Le perdite sono comunque quelle minime.

**Quantili che si incrociano.** Le rette dei diversi quantili sono stimate separatamente e possono incrociarsi dentro i dati (il quantile 0,25 sopra lo 0,75 in qualche riga). Trama non le corregge: segna le righe nella colonna *Incrocio* e lo conta nelle note.

## Intervalli bootstrap (facoltativi)

Pagina *Intervalli*, spenti per impostazione predefinita. Sono intervalli **percentili**: si ricampionano le righe (risposta e predittori insieme) con un generatore con **seme** salvato nella ricetta, quindi lo stesso progetto dà sempre gli stessi intervalli.

- *Repliche bootstrap*: da 99 a 9.999 (consigliate da 199 a 1.999; predefinito 999).
- Un ricampionamento serve tutti i quantili della replica.
- Una replica in cui manca un livello di un predittore categorico, o in cui il disegno perde rango, è scartata per intero; la tabella *Bootstrap* conta le scartate per motivo.
- I limiti sono quantili empirici (interpolazione lineare) delle repliche valide, e si calcolano solo se almeno l'**80%** delle repliche è valido; altrimenti restano vuoti e la nota dice perché.
- Non ci sono errori standard né valori p da formule dei minimi quadrati.

## Il dialogo

Cinque pagine; **Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** attraversa ogni tabella e casella. Il dialogo sta in 1024×768.

1. **Dati.** *Risposta*, la tabella dei *Predittori* (spunta e *Categorico*; le colonne di testo sono sempre categoriche), *Etichette di riga*.
2. **Modello.** *Quantili*: valori separati da punto e virgola, con la virgola decimale in italiano (`0,25; 0,5; 0,75`). I pulsanti 0,1 · 0,25 · 0,5 · 0,75 · 0,9 aggiungono o tolgono un valore comune. Poi *Livelli di riferimento* e *Solo intercetta*.
3. **Intervalli.** *Intervalli bootstrap*, *Repliche bootstrap*, *Seme casuale*, *Livello di confidenza (%)*.
4. **Previsioni.** Il foglio a cui applicare il modello e, per ogni predittore, la colonna da cui leggerlo; *Etichette di riga della previsione*.
5. **Grafico.** *Mostra grafico*, il predittore continuo sull'asse X, i valori fissi degli altri (vuoto = media o livello di riferimento) e la *Fascia tra quantili* (tra il quantile più basso e il più alto).

Un errore riporta il dialogo sulla pagina e sul campo giusti. Quantili ripetuti, fuori da (0, 1) o più di cinque sono rifiutati prima di ogni calcolo; un termine costante o combinazione dei precedenti è rifiutato con il nome del termine (**rango incompleto**).

## Righe usate, escluse e incomplete

Contano solo la risposta e i predittori scelti. Una riga è **esclusa** se una di quelle celle è esclusa con *Modifica → Escludi*, **incompleta** se manca un valore, **usata** altrimenti. Servono più righe usate che coefficienti. Una riga con i predittori completi ma senza risposta riceve comunque i quantili stimati (stato *Solo prevista*).

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Coefficienti** | quantile, termine, stima, [IC inferiore e superiore con il bootstrap], soluzione (unica / non unica) |
| **Riepilogo della stima** | per quantile: perdita, perdita con la sola intercetta, pseudo R1 di Koenker–Machado, righe usate / escluse / incomplete, parametri, residui nulli, soluzione, stato, metodo HiGHS |
| **Quantili stimati** | una riga per ogni riga del foglio: riga d'origine, etichetta, stato, osservato, un valore per quantile `Q(0,25)`…, incrocio, motivo |
| **Predittori** | tipo, livello di riferimento, livelli e termini |
| **Bootstrap** | repliche richieste e valide, scartate per motivo, minimo di repliche valide, seme, livello |
| **Associazione della previsione**, **Previsioni sul foglio** | con un foglio di previsione, vedi sotto |
| **Profilo del grafico**, **Dati delle linee del grafico** | con il grafico |
| **Note** | soluzioni non uniche, incroci, bootstrap |

A schermo e nei file ci sono **tutte le cifre** dei risultati.

## Applicare il modello a un altro foglio

**Previsioni sul foglio** ha una riga per ogni riga del foglio scelto, nell'ordine del foglio, con lo stato: *OK*, *Livello non visto* (un livello che non era nei dati di stima), *Valore mancante* o *Valore non valido*, e il motivo.

| Cambia | Effetto |
| --- | --- |
| una cella del foglio di **previsione** | si rifanno solo le previsioni: **nessuna nuova stima, nessun nuovo bootstrap** |
| una cella, un'esclusione o una riga del foglio di **stima** | ogni quantile è stimato di nuovo **una volta** |
| Annulla / Ripeti | tornano i risultati di prima senza rifare stime già fatte |
| grafico (titolo, fascia, stile, esportazione) | nessuna nuova stima |

Il calcolo si può **annullare** tra un quantile e l'altro e tra una replica e l'altra: resta l'ultimo risultato completo, mai uno parziale.

## Confronto con R

Sui casi del pacchetto le stime e le perdite coincidono con `quantreg::rq` (metodo `br`) e con l'oracolo Python. Su 5 insiemi sintetici fino a 20.000 righe (con valori ripetuti), dove la soluzione è unica le stime coincidono con `rq` entro circa 5e-15 relativo, le perdite entro 3e-16; dove `rq` avvisa «Solution may be nonunique» Trama segna *Non unica* sugli stessi casi (le stime possono essere un altro vertice con la stessa perdita). Lo script è in `tests/data/quantile_regression/confronto_R/`; Trama non dipende da R.

## Prestazioni

Container Linux, Python 3.13: 50.000 righe, 6 predittori (8 coefficienti), 3 quantili in circa 2,9 s con un picco di memoria Python/NumPy di circa 26 MiB; la stessa ricetta una seconda volta circa 0,1 s. Bootstrap su 2.000 righe, 199 repliche, 3 quantili: circa 12 s. Annullare ferma il calcolo alla fine della stima o della replica in corso: meno di 1 s sulle 50.000 righe, pochi centesimi di secondo nel bootstrap. Il bootstrap è limitato a 20 milioni di righe × repliche × quantili. Lo script è `tests/bench_quantile.py`.
