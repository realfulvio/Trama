# Meta-analisi cumulativa

La [meta-analisi delle stime](meta-analysis.md) può ripetere la sintesi aggiungendo uno studio alla volta, in un ordine scelto da te (di solito l’anno di pubblicazione). Si vede così come la stima e il suo intervallo sono cambiati man mano che arrivavano gli studi. È una scheda in più della stessa analisi e parte spenta: con l’opzione spenta l’analisi resta quella di prima, con gli stessi fogli, lo stesso grafico e gli stessi numeri. English version: [Cumulative meta-analysis](meta-cumulative.en.md).

## Come attivarla

1. **Analizza → Esplorazione e sintesi dei dati → Meta-analisi delle stime**, oppure **Cambia parametri** su un’analisi esistente.
2. Nella scheda **Variabili** scegli come sempre Studio, Stima, Errore standard e Misura; nella scheda **Opzioni** il modello di sintesi e l’intervallo.
3. Nella scheda **Cumulativa** spunta **Analisi cumulativa**, scegli la **Colonna dell’ordine cumulativo** e il **Verso dell’ordine cumulativo**.
4. Lascia spuntato **Aggiungi il grafico cumulativo collegato** (campo *Grafico cumulativo*) se vuoi anche il grafico collegato. Premi Esegui analisi.

La scheda non è disponibile quando è scelta una colonna dei [sottogruppi](meta-subgroups.md): un avviso lo spiega e i campi restano disattivati. Si può usare insieme a *Omissione di uno studio alla volta*.

## Ordine

* **(ordine del foglio)**: gli studi entrano nell’ordine delle righe.
* **Una colonna numerica** (per esempio l’anno), crescente o decrescente. A parità di valore gli studi mantengono l’ordine del foglio, anche in ordine decrescente. Gli interi grandi (identificativi a 64 bit) sono confrontati in modo esatto.

Ogni studio usato nella sintesi deve avere nella colonna dell’ordine un numero finito. Una cella vuota, esclusa, non numerica o infinita ferma l’analisi con un errore sul campo che indica la riga d’origine, per esempio `Colonna dell'ordine cumulativo: la riga di origine 3 è vuota.` I filtri e gli ordinamenti di sola visualizzazione non cambiano l’ordine. Trama non sceglie mai l’ordine da sola e non fa test a ogni passo.

## Calcolo

Al passo *k* entrano i primi *k* studi nell’ordine scelto.

* **Passo 1**: lo studio da solo, con il suo intervallo normale `y ± z·ES` anche quando l’intervallo dell’analisi è Knapp–Hartung modificato. Q, I² e tau² non sono definiti e restano vuoti; la colonna *Nota* lo dice.
* **Dal passo 2**: la stessa sintesi dell’analisi principale (stesso modello, effetto comune o effetti casuali Paule–Mandel, stesso intervallo, stesso livello) sui primi *k* studi. Q e I² sono calcolati con tau² = 0, come nel foglio Eterogeneità: `I² = max(0, 1 − (k − 1)/Q)`.
* **Ultimo passo**: coincide cifra per cifra con la stima del foglio *Sintesi*.

Con **Rapporto** il calcolo è sul logaritmo; stima e limiti tornano rapporti con un solo esponenziale, mentre la colonna *ES (scala di analisi)* resta sulla scala logaritmica.

Se a un passo la stima di Paule–Mandel non converge, quel passo resta nel foglio con le celle vuote e la nota `Non calcolato: …` seguita dal motivo; gli altri passi sono calcolati lo stesso. Servono al massimo 200 studi. Il calcolo si può annullare fra un passo e l’altro.

## Foglio Cumulativa

Una riga per passo: *Passo*, *Studio aggiunto*, *Riga di origine*, *Ordine*, *Studi*, *Stima*, *ES (scala di analisi)*, *Inferiore*, *Superiore*, *Q*, *I² (%)*, *Tau²*, *Nota*. La riga di origine distingue due studi con la stessa etichetta. Ogni numero mostra tutte le cifre a schermo, nella copia e nel CSV.

## Grafico cumulativo

Il grafico collegato legge il foglio Cumulativa: un passo per riga, il passo 1 in alto, l’effetto sull’asse X e gli intervalli orizzontali. Il passo 1 è un quadrato vuoto, i passi intermedi quadrati pieni, l’ultimo passo un rombo scuro (è la stima della sintesi). La linea tratteggiata segna nessun effetto: 0 per le differenze, 1 per i rapporti su asse logaritmico. Le etichette sono prese alla lettera e riportano la riga d’origine, per esempio `3. + Studio $ (riga 1)`.

Il forest plot dell’analisi resta com’è. I due grafici si riaprono insieme con il progetto e ognuno conserva il proprio stile (titolo, colori, formato). A schermo il grafico si adatta alla finestra: con molti passi conviene ingrandirlo con lo zoom o esportarlo, perché l’esportazione usa l’altezza calcolata sul numero di passi.

## Esempio

Il progetto [Meta-analisi-cumulativa.alab](examples/Meta-analisi-cumulativa.alab) contiene i dati qui sotto (foglio *Studi*, effetto comune, ordine per Anno crescente) e un secondo foglio di rapporti con Paule–Mandel.

| Studio | Anno | Differenza | SE |
|---|---|---|---|
| Studio $ | 2022 | 4 | 0.5 |
| Studio $ | 2020 | 0 | 0.5 |
| Terzo | 2022 | 1 | 0.5 |
| Quarto | 2021 | 3 | 0.5 |
| Escluso | 2019 | | 0.5 |

*Escluso* non ha stima e non entra. I due studi del 2022 mantengono l’ordine del foglio (riga 1 poi riga 3):

| Passo | Studio aggiunto | Riga | Stima | ES | Q | I² (%) |
|---|---|---|---|---|---|---|
| 1 | Studio $ | 2 | 0 | 0.5 | | |
| 2 | Quarto | 4 | 1.5 | 0.35355339059327379 | 18 | 94.44444444444444 |
| 3 | Studio $ | 1 | 2.3333333333333330 | 0.28867513459481287 | 34.666666666666664 | 94.23076923076923 |
| 4 | Terzo | 3 | 2 | 0.25 | 40 | 92.5 |

L’ultimo passo è la stima della sintesi: 2 con intervallo da 1.51000900386498627 a 2.48999099613501373.

## Verifiche

Il caso del pacchetto di accettazione (`tests/data/meta_cumulative/atteso.json`, `verifica.py`, con l’adattatore `tests/meta_cumulative_adapter.py`) e un confronto indipendente con `cumul()` di **metafor** 4.4.0 su R 4.3.3 (`oracolo-metafor.R`, `metafor-cumul.csv`): effetto comune, Paule–Mandel con intervallo normale e con Knapp–Hartung modificato, varianze diverse, tau² al confine; scarto relativo massimo 9,4·10⁻¹⁵. metafor calcola I² dalla tau² stimata, Trama da Q come nel foglio Eterogeneità: per questo I² non fa parte del confronto. Il benchmark `benchmark.py` misura 200 studi.

## Limiti

* Un solo ordine per analisi; per confrontare due ordini si duplica l’analisi.
* Niente test a ogni passo e niente correzione per i confronti ripetuti: il grafico descrive, non decide.
* Non disponibile insieme ai sottogruppi.
* Al massimo 200 studi.
