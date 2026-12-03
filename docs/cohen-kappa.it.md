# Kappa di Cohen

[Indice delle guide](indice.md) · [English](cohen-kappa.md)

Usa **Confronto tra gruppi → Concordanza tra valutatori (kappa di Cohen)** quando due valutatori, due strumenti o due letture assegnano gli stessi soggetti a delle categorie e vuoi sapere quanto concordano **oltre quello che darebbe il caso**. Con tre o più valutatori usa la [kappa di Fleiss](fleiss-kappa.it.md).

## Dati

Una riga per soggetto e una colonna per ciascuna valutazione. Le valutazioni possono essere testo, numeri o valori logici. Una riga con una valutazione mancante (vuota, esclusa o fatta solo di spazi) viene lasciata fuori e contata in **Incomplete pairs**. Una categoria usata da un solo valutatore ha comunque la sua riga e la sua colonna.

Testo e numeri sono categorie diverse: il testo `01` e il numero `1` restano distinti. Se un testo e un numero finirebbero con la stessa etichetta (il testo `1` e il numero `1`), Trama rifiuta i dati e chiede di usare un solo tipo in entrambe le colonne.

## Esempio

Il pacchetto Windows contiene `docs/examples/cohen-kappa-ratings.csv`: 32 soggetti valutati *Mild*, *Moderate $* o *Severe* da due valutatori (il `$` fa parte dell'etichetta, serve a provare i caratteri speciali). Due righe hanno una valutazione mancante, quindi le coppie complete sono 30:

| Valutatore A ↓ / Valutatore B → | Mild | Moderate $ | Severe |
|---|---:|---:|---:|
| Mild | 8 | 2 | 1 |
| Moderate $ | 1 | 7 | 2 |
| Severe | 0 | 3 | 6 |

I valutatori concordano su 21 soggetti su 30, una concordanza osservata di 0,70. Dai totali di riga (11, 10, 9) e di colonna (9, 12, 9), il solo caso darebbe 1/3. Quindi kappa = (0,70 − 1/3) / (1 − 1/3) = **0,55**.

Con pesi **Lineare** kappa vale **0,615**, con pesi **Quadratico** **0,684**. La kappa pesata dà un credito parziale ai disaccordi vicini (Mild contro Moderate) e penalizza di più quelli lontani (Mild contro Severe).

## Opzioni

Scheda **Valutazioni**

| Campo | A cosa serve |
|---|---|
| Primo valutatore | Le sue categorie sono le righe della matrice. |
| Secondo valutatore | Le sue categorie sono le colonne. Deve essere una colonna diversa. |
| Pesi | **Non pesato**: ogni disaccordo conta uguale. **Lineare**: il costo cresce con la distanza fra le due categorie nell'ordine. **Quadratico**: con il quadrato della distanza. |
| Ordine delle categorie | L'ordine delle categorie. Se lo lasci vuoto Trama usa un ordine automatico (numeri crescenti, poi False/True, poi il testo in ordine alfabetico), ammesso solo con **Non pesato**. Lineare e Quadratico richiedono un ordine esplicito, perché i pesi dipendono da quello. |

Usa i pesi solo se le categorie hanno un ordine naturale (lieve, moderato, grave). Per le scale ordinali la scelta più comune è il peso quadratico, che dà un valore vicino a una correlazione intraclasse.

**L'editor dell'ordine.** **Su** e **Giù** (oppure **Alt+Su** / **Alt+Giù**) spostano una categoria. Una nota arancione elenca le categorie presenti nei dati ma assenti dall'ordine, e quelle nell'ordine che non ci sono più nei dati. **Proponi** mantiene il tuo ordine, toglie le categorie sparite e aggiunge in fondo quelle nuove. **Ripristina** riporta l'ordine di partenza, **Svuota** lo cancella.

Scheda **Intervallo e grafico**

| Campo | A cosa serve |
|---|---|
| Intervallo di confidenza | **Nessuno** o **Bootstrap percentile**. |
| Livello di confidenza (%) | Predefinito 95. |
| Repliche | Da 199 a 20.000 (predefinito 1.999). |
| Seme | Predefinito 0. Lo stesso seme dà lo stesso intervallo. |
| Mostra grafico | Disegna la matrice di concordanza (attivo di base). |

## Come si calcola

Con N coppie complete, nᵢⱼ i conteggi, rᵢ e cⱼ i totali di riga e di colonna e wᵢⱼ il costo di un disaccordo (0 sulla diagonale; 1, |i − j| o (i − j)² altrove):

```text
kappa = 1 − N · Σ wᵢⱼ nᵢⱼ / Σ wᵢⱼ rᵢ cⱼ
```

I conteggi attesi sono rᵢ · cⱼ / N. I risultati coincidono con quelli di `statsmodels` con lo stesso ordine.

Il bootstrap estrae ogni volta N coppie intere dalla tabella osservata, ricalcola kappa e prende i percentili. Una replica con una sola categoria non ha kappa e viene saltata; se meno del 90% delle repliche è utilizzabile, l'intervallo resta vuoto e lo stato dice *Too few valid resamples*. Un bootstrap lungo si ferma con **Annulla**, che conserva il risultato precedente.

## Risultati

1. **Agreement**: coppie complete e incomplete, concordanza osservata, kappa, intervallo di confidenza, repliche valide e stato (**OK**, **Undefined kappa** o **Too few valid resamples**).
2. **Counts**: la matrice di concordanza.
3. **Expected counts**: quello che darebbe il caso con gli stessi totali.
4. **Category totals**: quante volte ogni valutatore ha usato ogni categoria.
5. **Settings**: tutto quello che serve per riprodurre il risultato.

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano. Il grafico disegna la matrice con il conteggio in ogni cella e la diagonale evidenziata; il titolo riporta i pesi e kappa. **Formato grafico** e l'**Ispettore** cambiano titoli e testi senza ricalcolare.

## Come leggere kappa

* 1 è la concordanza perfetta, 0 è quella del caso, valori negativi indicano meno concordanza del caso.
* Kappa dipende da come sono distribuite le categorie. Quando una categoria è molto frequente, kappa può essere bassa anche se i valutatori concordano sulla maggior parte dei soggetti. Riporta con kappa anche la concordanza osservata e la tabella.
* Le scale pubblicate ("0,41–0,60 moderata" e simili) sono convenzioni, non regole. Indica sempre quali pesi hai usato.
* Kappa non è definita quando tutte le coppie complete cadono in una sola categoria; la concordanza osservata viene riportata lo stesso.

## Limiti ed errori

Fino a 50.000 coppie complete e 20 categorie. Ogni errore lascia aperto il dialogo e indica il campo. Se una modifica al foglio rende impossibile l'analisi salvata (per esempio una categoria nuova scritta in una cella), l'ultimo risultato valido resta, segnato come non aggiornato, e il dialogo si riapre su **Ordine delle categorie**, dove **Proponi** sistema l'ordine.

Non inclusi: valori p per kappa, distanze personalizzate fra le categorie, più di due valutatori.
