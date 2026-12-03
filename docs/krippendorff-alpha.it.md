# Alfa di Krippendorff

Scegli **Confronto tra gruppi → Affidabilità tra valutatori (alfa di Krippendorff)** quando due o più valutatori classificano o misurano gli stessi soggetti e **non tutti hanno giudicato tutti i soggetti**. L'alfa usa ogni soggetto con almeno due giudizi e ammette cinque metriche: nominale, ordinale, intervallo, rapporto e circolare. Se ogni soggetto ha lo stesso numero di giudizi nominali puoi usare anche il [kappa di Fleiss](fleiss-kappa.it.md); per due valutatori c'è il [kappa di Cohen](cohen-kappa.md).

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
| Metrica | **Nominale**, **Ordinale**, **Intervallo**, **Rapporto** oppure **Circolare**. |
| Periodo (U) | Solo con la metrica circolare: la lunghezza di un giro, predefinito 360. Vedi [Rapporto e circolare](#rapporto-e-circolare). |
| Ordine delle categorie | Solo con la metrica ordinale: l'elenco completo delle categorie, vedi sotto. |

* **Giudizi mancanti.** Celle vuote, escluse o fatte solo di spazi sono giudizi mancanti, **mai la categoria 0**: lo 0 scritto nel foglio è una categoria come le altre.
* **Soggetti usati.** Ogni riga con almeno due giudizi conta, anche se mancano altri giudizi. Le righe con zero o un giudizio vengono **omesse prima di contare le frequenze marginali** ed elencate con il motivo (*Nessun giudizio*, *Un solo giudizio*). Una categoria che compare solo in una riga omessa non entra nel calcolo.
* **Categorie.** Il testo resta com'è scritto, spazi e simboli compresi (`A` e `A ` sono diverse). I numeri interi restano esatti anche se molto grandi (`100000000000000000001`), gli altri numeri nella forma esatta più breve, i valori logici come `True` e `False`. Testo e numeri sono categorie diverse; il testo `7` e il numero `7` insieme vengono rifiutati.
* **Intervallo**, **Rapporto** e **Circolare** richiedono che ogni categoria sia un numero finito: con una categoria di testo o logica l'analisi si ferma sul campo Metrica (Rapporto e Circolare elencano tutte le categorie di questo tipo). **Rapporto** richiede anche valori maggiori o uguali a zero: il messaggio elenca i valori negativi e la riga e la colonna di origine del primo. I valori infiniti vengono rifiutati con ogni metrica, con la loro riga di origine. Si controllano solo i giudizi abbinabili: un valore in una riga omessa non ferma l'analisi.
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
| Rapporto | ((c − k) / (c + k))², 0 fra due zeri |
| Circolare | sin²(π d / U), d = (c − k) ridotta modulo U |

Tutte le somme sono frazioni esatte e ogni valore riportato è arrotondato una sola volta; con la metrica circolare ogni sin² viene arrotondato una volta in doppia precisione prima delle somme esatte. Quando tutti i giudizi abbinabili hanno lo stesso valore De = 0 e α è **non stimabile**: lo Stato lo dice e le coincidenze restano visibili. Un'α negativa (disaccordo maggiore di quello atteso) conserva il segno. Senza soggetti con almeno due giudizi l'analisi si ferma con un messaggio.

### Intervallo bootstrap

Nella pagina **Intervallo e grafico** scegli **Bootstrap percentile**. Livello (default 95%, accetta la virgola), Repliche (da 199 a 20.000, default 1.999) e Seme (da 0 a 2⁶⁴ − 1) compaiono solo con il bootstrap; nascosti, non vengono controllati e conservano il loro contenuto.

Ogni replica estrae i **soggetti interi** con reinserimento. I soggetti con gli stessi conteggi per categoria sono intercambiabili, quindi l'estrazione è una multinomiale sui vettori di conteggi distinti: nessuna matrice soggetti × repliche. Per ogni replica si ricalcolano le frequenze marginali, il disaccordo atteso e, con la metrica ordinale, le distanze. Una replica con un solo valore non ha α: viene contata a parte. L'intervallo è percentile bilaterale con interpolazione lineare fra le statistiche d'ordine (`numpy.quantile(..., method="linear")`) e richiede almeno due repliche valide. Lo stesso seme dà lo stesso intervallo; il calcolo con il bootstrap ha il pulsante **Annulla**, che non pubblica risultati parziali.

Il bootstrap è per soggetti, non quello dei valori abbinabili descritto da Krippendorff: gli intervalli possono differire da quelli di altri programmi.

## Rapporto e circolare

**Rapporto** serve per grandezze con uno zero vero (conteggi, concentrazioni, durate): la distanza dipende dalla differenza relativa, quindi 1 e 2 distano quanto 100 e 200, e ogni valore dista 1 da 0. Moltiplicare tutti i valori per lo stesso numero positivo (un cambio di unità) lascia α invariata. Le somme sono frazioni esatte, quindi valori vicini al massimo double (10³⁰⁸) non vanno in overflow.

**Circolare** serve per angoli, direzioni, ore del giorno o mesi: un valore e lo stesso valore un periodo dopo sono lo stesso punto. Scrivi il **Periodo (U)**: 360 per i gradi, 24 per le ore, 12 per i mesi, 2π (o `2pi`) per i radianti; è accettato ogni numero finito maggiore di 0 o un multiplo positivo di π. La differenza fra due valori viene ridotta modulo U prima di calcolare sin², quindi sono ammessi angoli negativi e più giri e 359 e 1 sono vicini. Le categorie restano come sono scritte (720 e 0 sono due righe delle matrici a distanza 0). Il campo Periodo compare e viene letto solo con la metrica circolare; nascosto, conserva il contenuto e non viene controllato. U = 0, un periodo negativo o non numerico ferma l'analisi su quel campo.

Il riepilogo mostra il **Periodo** subito dopo la Metrica e il foglio delle impostazioni lo registra come scritto (`2π = 6.283185307179586`). Se tutti i giudizi abbinabili sono lo stesso angolo modulo U, De = 0 e lo Stato lo dice.

Dati di prova `tests/data/krippendorff_alpha/rapporto_circolare/dati.csv` (le righe *f* vuota e *d* con un solo giudizio sono omesse); [`alfa-rapporto-circolare.alab`](examples/alfa-rapporto-circolare.alab) nella stessa cartella contiene le due analisi (circolare con 1.999 repliche, seme 2026):

| Metrica | Colonne | Soggetti | Giudizi | Do | De | α |
|---|---|---|---|---|---|---|
| Rapporto | R1–R3 | 5 | 13 | 0,3418803418803419 | 0,4743244158972875 | 0,279226768806322 |
| Circolare, U = 360 | C1–C3 | 5 | 13 | 0,07842068619636308 | 0,5389488398138774 | 0,8544932646604357 |

Il valore di rapporto coincide con `irr::kripp.alpha(..., "ratio")` (R 4.3.3, irr 0.85) e con il pacchetto Python `krippendorff`; quello circolare con l'oracolo consegnato (solo libreria standard) e con il pacchetto `krippendorff` con la distanza sin²(π(x − y)/U), sempre entro 10⁻¹⁵. Permutare i valutatori, moltiplicare R per 100 o aggiungere 360 a una colonna C dà la stessa α.

## Risultati

1. **Alfa di Krippendorff**: Metrica, Periodo (solo circolare), Soggetti, Giudizi abbinabili, Righe senza giudizi, Righe con un giudizio, Categorie, Disaccordo osservato, Disaccordo atteso, Alfa, IC inferiore, IC superiore, Repliche valide, Repliche non stimabili, Stato.
2. **Coincidenze osservate**: la matrice o(c,k) con i totali n(c); il totale generale è n.
3. **Coincidenze attese**: la matrice e(c,k).
4. **Distanze**: δ²(c,k) della metrica scelta.
5. **Soggetti**: riga di origine, soggetto, numero di giudizi e conteggi per categoria di ogni soggetto usato.
6. **Righe omesse** (solo se ce ne sono): riga di origine, soggetto, motivo e numero di giudizi.
7. **Impostazioni**: colonne, metrica, ordine, categorie, formule e parametri del bootstrap.

A schermo si vedono tutte le cifre memorizzate e **Copia** le scrive così. Le categorie nelle matrici seguono l'ordine della metrica (con l'ordinale, l'ordine scelto).

Il grafico è la **mappa delle coincidenze osservate**: righe e colonne sono le categorie nello stesso ordine del foglio, la diagonale di accordo è bordata e ogni cella riporta la coincidenza (interi esatti, gli altri con quattro cifre significative). Il grafico segue i dati: si ricalcola con il foglio. Titolo, stile e **Mostra grafico** non ripetono il bootstrap.

## Limiti

Non sono inclusi il bootstrap dei valori abbinabili di Krippendorff e i valori p rispetto a un'alfa minima. Fino a 200 valutatori, 100 categorie e 200.000 soggetti abbinabili.

Su un Xeon a 2,1 GHz (4 CPU logiche) 50.000 soggetti × 8 valutatori con il 20% di giudizi mancanti e 5 categorie richiedono circa 0,25 s senza intervallo e 0,6 s con 1.999 repliche, per ciascuna metrica, con un picco di memoria tracciata sotto i 17 MB (`tests/bench_krippendorff_alpha.py`). Con 50.000 righe × 6 giudizi e 24 valori distinti (`--raters 6 --missing 0 --levels 24`, 17.453 schemi di giudizi distinti) uno Xeon a 2,3 GHz impiega 0,7 s senza intervallo e 3,0 s con 1.999 repliche per Rapporto e per Circolare, picco tracciato 48 MB; Annulla ferma il bootstrap entro circa 0,25 s.

Riferimento: K. Krippendorff, *Computing Krippendorff's Alpha-Reliability* (2011).
