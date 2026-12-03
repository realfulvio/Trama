# Coefficiente di concordanza di Lin

Scegli **Confronto tra gruppi → Coefficiente di concordanza di Lin** (accanto alle due analisi Bland–Altman) quando due metodi misurano la stessa grandezza sugli stessi campioni e vuoi sapere quanto i valori stanno sulla retta **Y = X**. Il CCC (Lin 1989) unisce in un solo numero la precisione (quanto i punti stanno vicini a una retta, cioè r di Pearson) e l'accuratezza (quanto quella retta è vicina all'identità, cioè il fattore Cb). Per vedere *dove* e *di quanto* i metodi differiscono usa anche [Bland–Altman](bland-altman-repeated.md); per una retta che stima la relazione fra i metodi c’è la [regressione di Deming](deming-paired.md).

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## r di Pearson non è concordanza

Nel progetto di esempio la colonna `affine` vale esattamente 2·X + 1. I punti stanno tutti su una retta, quindi **r di Pearson = 1**, ma quella retta non è Y = X: un metodo darebbe sempre il doppio più uno. Il CCC lo dice: **CCC = 0,5132743362831859**, con Cb = 0,5132743362831859 (CCC = r · Cb). Nel grafico i punti si allontanano dalla retta tratteggiata dell'identità.

## Un esempio

`esempio-iniziale.alab` (sorgente `tests/data/lin_ccc/`; nel portabile `docs/examples/concordanza-lin.alab` contiene già i sei confronti) ha un metodo di riferimento X e sei colonne da confrontare con X. La riga s06 non ha X: viene omessa in ogni confronto e compare fra le righe omesse.

| id | X | Y | affine | opposta | identica | costante | incompleta |
|---|---|---|---|---|---|---|---|
| s01 | 0 | 1 | 1 | 6 | 0 | 4 | 1 |
| s02 | 1 | 1,5 | 3 | 5 | 1 | 4 | |
| s03 | 2 | 1,75 | 5 | 4 | 2 | 4 | 2 |
| s04 | 4 | 5 | 9 | 2 | 4 | 4 | 4 |
| s05 | 6 | 5,25 | 13 | 0 | 6 | 4 | 6 |
| s06 | | 99 | 99 | 99 | 99 | 4 | 99 |

| Confronto con X | Coppie | CCC | r di Pearson | Cb | Differenza media Y − X |
|---|---|---|---|---|---|
| Y | 5 | 0,9289684990735022 | 0,9515603127202037 | 0,9762581379816916 | 0,3 |
| affine | 5 | 0,5132743362831859 | 1 | 0,5132743362831859 | 3,6 |
| opposta | 5 | −0,9354838709677419 | −1 | 0,9354838709677419 | 0,8 |
| identica | 5 | 1 | 1 | 1 | 0 |
| costante | 5 | 0 | non stimabile | 0 | 1,4 |
| incompleta | 4 | 0,9714285714285714 | 0,9897782665572894 | 0,9814608021324381 | 0,25 |

Gli stessi valori escono dall'oracolo del pacchetto (`oracolo.py`, solo libreria standard) e da R, `DescTools::CCC` ed `epiR::epi.ccc` (`oracolo.R`). Trama calcola con somme esatte, quindi in qualche caso l'ultima cifra è quella dell'arrotondamento corretto e non quella dell'oracolo in virgola mobile (per esempio r = 0,9515603127202037 invece di …036). Unica differenza voluta: con `costante` (DS di Y = 0) i due pacchetti R restituiscono NA, mentre Trama segue la convenzione della specifica: D > 0, quindi CCC = 2 cov / D = 0 e solo r non è stimabile. L'intervallo z di Fisher coincide con quello di R entro 10⁻¹⁰ in tutti i casi in cui è definito.

## Dati

Una riga per coppia: lo stesso soggetto o campione misurato con i due metodi. Nella pagina **Metodi**:

| Campo | Significato |
|---|---|
| Metodo X | La colonna del primo metodo (di solito il riferimento). |
| Metodo Y | La colonna del secondo metodo. La differenza media è Y − X: scambiando X e Y cambia solo il segno della differenza e dello spostamento di posizione, mentre CCC, r e Cb restano identici. |
| Identificativo di riga (facoltativo) | Una colonna con un nome per ogni riga, riportato nei fogli delle coppie e delle righe omesse. Il dialogo propone una prima colonna di testo con valori tutti diversi. |

La stessa colonna in X e in Y viene rifiutata subito, nel dialogo. Due colonne diverse con valori identici sono invece un confronto valido (il dialogo lo segnala con una nota): il CCC vale 1.

Una riga entra nel calcolo solo se ha un numero finito in **entrambi** i metodi. Una cella vuota, esclusa, di testo, logica o non finita omette l'intera riga, che compare nel foglio **righe omesse** con la riga di origine, l'identificativo, i due valori e il motivo (per esempio «X mancante», «Y esclusa», «Y non numerica»).

## Calcolo

Momenti centrali con divisore N, anche per la covarianza:

- D = var X + var Y + (media X − media Y)²
- CCC = 2 cov / D
- r = cov / (DS X · DS Y), Cb = 2 DS X DS Y / D, quindi CCC = r · Cb
- spostamento di scala v = DS Y / DS X, spostamento di posizione u = (media Y − media X) / √(DS X · DS Y)

Se una delle DS è 0, r non è stimabile ma il CCC è definito finché D > 0 (vale 0). Se D = 0, cioè ogni coppia ha lo stesso valore costante in entrambi i metodi, il CCC non è stimabile e lo stato lo spiega.

Le somme sono esatte: ogni valore in ingresso è un multiplo intero di una stessa potenza di due, quindi le somme di x, y, x², y² e xy si fanno con interi e ogni valore riportato è un solo arrotondamento del valore esatto. Un grande scostamento comune (per esempio 10⁹ aggiunto a entrambi i metodi) non cambia il risultato oltre l'arrotondamento dei dati stessi; cambiare l'unità di misura di entrambi i metodi non cambia il CCC.

## Intervallo di confidenza

Nella pagina **Intervallo e grafico**:

- **Nessuno**: solo le stime.
- **Asintotico (z di Fisher)**: l'intervallo di Lin sulla scala atanh(CCC), con la varianza del 1989 corretta nel 2000, lo stesso di `DescTools::CCC(ci = "z-transform")` ed `epiR::epi.ccc`. Richiede almeno 3 coppie, r definito e diverso da 0 e |CCC| < 1; altrimenti lo stato dell'intervallo spiega perché manca.
- **Bootstrap percentile**: ricampiona coppie intere con reinserimento. Per ogni replica Trama estrae N indici di riga da `Generator(PCG64(seme))` e usa **gli stessi indici per X e per Y**. Una replica con D = 0 non ha CCC: viene contata fra le «repliche non stimabili». I limiti sono i quantili lineari al livello scelto delle repliche valide (ne servono almeno 2). Con lo stesso seme e gli stessi dati l'intervallo è sempre identico. Il calcolo non costruisce mai una matrice coppie × repliche: per 50.000 coppie e 1.999 repliche servono circa un secondo e pochi megabyte.

Il bootstrap si può annullare con **Annulla** nella barra di stato: un calcolo annullato non lascia risultati parziali. Le ultime repliche restano in memoria, quindi cambiare titolo o formato del grafico, nasconderlo e mostrarlo, o cambiare solo il livello, non ripete il ricampionamento.

## Risultati

| Foglio | Contenuto |
|---|---|
| CCC di Lin | Metodi, coppie, righe omesse, CCC con l'intervallo, r di Pearson, Cb, differenza media Y − X, spostamenti di scala e posizione, covarianza, repliche valide e non stimabili, stato del CCC e dell'intervallo. |
| metodi | Per X e per Y: colonna, coppie, media, DS e varianza con divisore N, minimo e massimo. |
| coppie | Riga di origine, identificativo, X, Y, differenza Y − X e media di X e Y per ogni coppia usata. |
| righe omesse | Solo se ce ne sono: riga di origine, identificativo, valori e motivo. |
| impostazioni | La ricetta, le formule e il riferimento. |

A schermo si vedono tutte le cifre; Copia ed Esporta scrivono i valori memorizzati con precisione piena.

## Grafico

Il grafico collegato mette il metodo X in ascissa e il metodo Y in ordinata, con la retta tratteggiata dell'identità Y = X, la stessa unità sui due assi e limiti comuni che comprendono tutte le coppie valide. Ogni punto conserva la sua riga del foglio: nell'Ispettore si legge, si formatta o si etichetta come in un normale grafico a dispersione. Si esporta in PNG, SVG e PDF (vettoriali) e si può mettere in un layout.

## Riferimenti

- Lin L. I-K. A concordance correlation coefficient to evaluate reproducibility. *Biometrics* 45 (1989) 255–268. https://pubmed.ncbi.nlm.nih.gov/2720055/
- Lin L. I-K. A note on the concordance correlation coefficient. *Biometrics* 56 (2000) 324–325.

## Non incluso

Misure ripetute per soggetto, CCC complessivo per più di due metodi, coppie pesate, test rispetto a un CCC minimo.
