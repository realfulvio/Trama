# Alfa di Krippendorff

Scegli **Confronto tra gruppi → Affidabilità tra valutatori (alfa di Krippendorff)** quando due o più valutatori classificano o misurano gli stessi soggetti e **non tutti hanno giudicato tutti i soggetti**. L'alfa usa ogni soggetto con almeno due giudizi e ammette tre metriche: nominale, ordinale e intervallo. Se ogni soggetto ha lo stesso numero di giudizi nominali puoi usare anche il [kappa di Fleiss](fleiss-kappa.it.md); per due valutatori c'è il [kappa di Cohen](cohen-kappa.md).

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## Un esempio

`esempio-iniziale.alab` (sorgente `tests/data/krippendorff_alpha/`; nel portabile `docs/examples/alfa-krippendorff.alab` contiene già le tre analisi) ha quattro valutatori V1–V4 e otto soggetti con livelli 1, 2 e 4. La spaziatura irregolare dei livelli è voluta: le tre metriche danno valori diversi.

| Soggetto | V1 | V2 | V3 | V4 | Giudizi |
|---|---|---|---|---|---|
| S1 | 1 | 1 | 1 | 2 | 4 |
| S2 | 1 | | 2 | | 2 (parziale) |
| S3 | 4 | 4 | | 2 | 3 (parziale) |
| S4 | 2 | 4 | 2 | 2 | 4 |
| S5 | | 2 | | 2 | 2 (parziale) |
| S6 | 4 | | | | 1: omesso |
| S7 | | | | | 0: omesso |
| S8 | 1 | 4 | 4 | 4 | 4 |

Restano 6 soggetti e n = 19 giudizi abbinabili. Risultati:

| Metrica | Disaccordo osservato Do | Disaccordo atteso De | α |
|---|---|---|---|
| Nominale | 0,5263157894736842 | 0,6900584795321637 | 0,23728813559322035 |
| Ordinale | 38,39473684210526 | 55,611111111111114 | 0,30958515169041484 |
| Intervallo | 2 | 2,935672514619883 | 0,3187250996015936 |

Gli stessi valori escono da `irr::kripp.alpha` (R) e dal pacchetto Python `krippendorff` (differenze sotto 10⁻¹⁵).

## Dati

Una riga per soggetto (unità), una colonna per valutatore. Nella pagina **Giudizi**:

| Campo | Significato |
|---|---|
| Soggetto (facoltativo) | Una colonna con un identificativo descrittivo, usato nei fogli dei risultati. Il dialogo propone una prima colonna di testo con valori tutti diversi. |
| Colonne dei valutatori | Due o più colonne, nell'ordine dell'elenco (Su, Giù). L'ordine dei valutatori non cambia α. |
| Metrica | **Nominale**, **Ordinale** oppure **Intervallo**. |
| Ordine delle categorie | Solo con la metrica ordinale: l'elenco completo delle categorie, vedi sotto. |

* **Giudizi mancanti.** Celle vuote, escluse o fatte solo di spazi sono giudizi mancanti, **mai la categoria 0**: lo 0 scritto nel foglio è una categoria come le altre.
* **Soggetti usati.** Ogni riga con almeno due giudizi conta, anche se mancano altri giudizi. Le righe con zero o un giudizio vengono **omesse prima di contare le frequenze marginali** ed elencate con il motivo (*Nessun giudizio*, *Un solo giudizio*). Una categoria che compare solo in una riga omessa non entra nel calcolo.
* **Categorie.** Il testo resta com'è scritto, spazi e simboli compresi (`A` e `A ` sono diverse). I numeri interi restano esatti anche se molto grandi (`100000000000000000001`), gli altri numeri nella forma esatta più breve, i valori logici come `True` e `False`. Testo e numeri sono categorie diverse; il testo `7` e il numero `7` insieme vengono rifiutati.
* **Intervallo** richiede che ogni categoria sia un numero finito: con una categoria di testo o logica l'analisi si ferma sul campo Metrica.
* Un **riquadro informativo** (mai un errore) segnala due colonne spuntate con lo stesso valore in ogni riga. Colonne replicate sono comunque ammesse.

Le esclusioni del progetto arrivano all'analisi come celle vuote. I filtri di **Visualizza → Filtra righe…** cambiano solo le righe mostrate: come per le altre analisi, il calcolo usa tutto il foglio e le esclusioni.

### Ordine delle categorie (ordinale)

Con la metrica ordinale il dialogo mostra **tutte le categorie** dei soggetti con almeno due giudizi, in ordine automatico (numeri crescenti, poi False e True, poi testo senza distinguere maiuscole). **Su**, **Giù**, **Alt+Su** e **Alt+Giù** spostano la categoria selezionata, **Inverti** rovescia l'elenco, **Automatico** torna all'ordine automatico. Un ordine impostato a mano viene salvato con l'analisi; se i dati cambiano, le categorie nuove compaiono in fondo con una nota e quelle sparite restano nell'elenco senza effetto. Con le metriche nominale e intervallo il campo è nascosto ma conserva l'ordine.

L'ordine cambia **solo** la metrica ordinale, e invertire l'intero ordine lascia α ordinale invariata.

## Calcolo

Per un soggetto u con mᵤ giudizi, ogni coppia ordinata di due giudizi diversi (c, k) aggiunge 1/(mᵤ − 1) alla coincidenza o(c,k). I totali di riga n(c) sono i giudizi abbinabili della categoria c e n = Σ n(c).

```text
e(c,k) = n(c) · (n(k) − [c = k]) / (n − 1)
Do = Σ o(c,k) δ²(c,k) / n
De = Σ e(c,k) δ²(c,k) / n
α  = 1 − Do / De
```

| Metrica | δ²(c,k) |
|---|---|
| Nominale | 1 se c ≠ k, 0 altrimenti |
| Ordinale | (Σ n(g) per g da c a k − (n(c) + n(k)) / 2)², nell'ordine delle categorie (Krippendorff) |
| Intervallo | (c − k)² |

Tutte le somme sono frazioni esatte e ogni valore riportato è arrotondato una sola volta. Quando tutti i giudizi abbinabili hanno lo stesso valore De = 0 e α è **non stimabile**: lo Stato lo dice e le coincidenze restano visibili. Un'α negativa (disaccordo maggiore di quello atteso) conserva il segno. Senza soggetti con almeno due giudizi l'analisi si ferma con un messaggio.

### Intervallo bootstrap

Nella pagina **Intervallo e grafico** scegli **Bootstrap percentile**. Livello (default 95%, accetta la virgola), Repliche (da 199 a 20.000, default 1.999) e Seme (da 0 a 2⁶⁴ − 1) compaiono solo con il bootstrap; nascosti, non vengono controllati e conservano il loro contenuto.

Ogni replica estrae i **soggetti interi** con reinserimento. I soggetti con gli stessi conteggi per categoria sono intercambiabili, quindi l'estrazione è una multinomiale sui vettori di conteggi distinti: nessuna matrice soggetti × repliche. Per ogni replica si ricalcolano le frequenze marginali, il disaccordo atteso e, con la metrica ordinale, le distanze. Una replica con un solo valore non ha α: viene contata a parte. L'intervallo è percentile bilaterale con interpolazione lineare fra le statistiche d'ordine (`numpy.quantile(..., method="linear")`) e richiede almeno due repliche valide. Lo stesso seme dà lo stesso intervallo; il calcolo con il bootstrap ha il pulsante **Annulla**, che non pubblica risultati parziali.

Il bootstrap è per soggetti, non quello dei valori abbinabili descritto da Krippendorff: gli intervalli possono differire da quelli di altri programmi.

## Risultati

1. **Alfa di Krippendorff**: Metrica, Soggetti, Giudizi abbinabili, Righe senza giudizi, Righe con un giudizio, Categorie, Disaccordo osservato, Disaccordo atteso, Alfa, IC inferiore, IC superiore, Repliche valide, Repliche non stimabili, Stato.
2. **Coincidenze osservate**: la matrice o(c,k) con i totali n(c); il totale generale è n.
3. **Coincidenze attese**: la matrice e(c,k).
4. **Distanze**: δ²(c,k) della metrica scelta.
5. **Soggetti**: riga di origine, soggetto, numero di giudizi e conteggi per categoria di ogni soggetto usato.
6. **Righe omesse** (solo se ce ne sono): riga di origine, soggetto, motivo e numero di giudizi.
7. **Impostazioni**: colonne, metrica, ordine, categorie, formule e parametri del bootstrap.

A schermo si vedono tutte le cifre memorizzate e **Copia** le scrive così. Le categorie nelle matrici seguono l'ordine della metrica (con l'ordinale, l'ordine scelto).

Il grafico è la **mappa delle coincidenze osservate**: righe e colonne sono le categorie nello stesso ordine del foglio, la diagonale di accordo è bordata e ogni cella riporta la coincidenza (interi esatti, gli altri con quattro cifre significative). Il grafico segue i dati: si ricalcola con il foglio. Titolo, stile e **Mostra grafico** non ripetono il bootstrap.

## Limiti

Non sono incluse le metriche di rapporto e circolare, il bootstrap dei valori abbinabili di Krippendorff e i valori p rispetto a un'alfa minima. Fino a 200 valutatori, 100 categorie e 200.000 soggetti abbinabili.

Su un Xeon a 2,1 GHz (4 CPU logiche) 50.000 soggetti × 8 valutatori con il 20% di giudizi mancanti e 5 categorie richiedono circa 0,25 s senza intervallo e 0,6 s con 1.999 repliche, per ciascuna metrica, con un picco di memoria tracciata sotto i 17 MB (`tests/bench_krippendorff_alpha.py`).

Riferimento: K. Krippendorff, *Computing Krippendorff's Alpha-Reliability* (2011).
