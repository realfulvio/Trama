# Sopravvivenza media ristretta (RMST)

[Indice delle guide](indice.md) · [English](restricted-mean-survival.md)

Usa **Analisi di sopravvivenza → Sopravvivenza media ristretta** per riassumere una curva di sopravvivenza con un solo numero, in unità di tempo: **nei primi τ di osservazione, quanto sopravvive in media un soggetto?** L'RMST è l'area sotto la curva di Kaplan–Meier da 0 all'orizzonte τ. Con due gruppi l'analisi dà anche la differenza e il rapporto delle due aree.

A differenza della mediana, l'RMST esiste anche quando la curva non scende mai sotto la metà. A differenza dell'hazard ratio, non presuppone rischi proporzionali, quindi resta facile da leggere anche quando le curve si incrociano. Dipende però da τ: riporta sempre l'orizzonte insieme al risultato.

## Dati

Una riga per soggetto:

| Campo | A cosa serve |
|---|---|
| Tempo | Tempo dall'origine comune all'evento o alla censura, 0 o più. |
| Stato | Se il soggetto ha avuto l'evento. Codici interi o di testo, un solo tipo per colonna. |
| Gruppo | Facoltativo. Vuoto per una sola coorte, oppure una colonna con **esattamente due** gruppi. |
| Gruppo di riferimento | Con un Gruppo: il gruppo a cui si confronta l'altro. Compare per primo in tutti i fogli. |

Una riga si usa solo se ha tutti i valori scelti; le celle escluse contano come mancanti. Il foglio **Settings** dice quante righe erano complete. Fino a 50.000 righe.

## Opzioni

Nella pagina **Codici e stima**:

| Campo | A cosa serve |
|---|---|
| Orizzonte | τ, nelle unità del Tempo. Obbligatorio, senza valore di partenza. Deve essere maggiore di 0 e non superare il follow-up più lungo di **ciascun** gruppo; la riga sotto il campo mostra il massimo utilizzabile. |
| Codice evento, Codice censura | I valori di Stato per evento (predefinito `1`) e censura (predefinito `0`). Nelle colonne di testo si leggono esattamente come scritti. |
| Livello di confidenza (%) | Predefinito 95. |
| Mostra grafico | Disegna le curve con le aree ombreggiate. |

**Scegliere τ.** Sceglilo in base alla domanda, prima di guardare le curve: un tempo che abbia senso clinico, per esempio 5 anni. τ non deve superare il follow-up di nessuno dei due gruppi, perché dopo quel punto la curva non è nota.

## Esempio

`docs/examples/rmst-cohorts.csv` nel pacchetto Windows: due coorti sintetiche di 6 soggetti, *Reference* (seguita fino a 8) e *Series $B* (fino a 9; il `$` fa parte del nome). Con τ = 6,5:

| Gruppo | RMST | ES | IC 95% |
|---|---:|---:|---|
| Reference | 4,2778 | 0,9288 | da 2,4574 a 6,0982 |
| Series $B | 5,0000 | 0,9742 | da 3,0906 a 6,9094 |

Nelle prime 6,5 unità di tempo, Series $B sopravvive in media 0,72 unità in più (IC 95% da −1,92 a 3,36, p = 0,59); il rapporto delle aree è 1,169 (da 0,660 a 2,070, p = 0,59). Con 12 soggetti la differenza sta ampiamente nel caso.

## Come si calcola

La curva di Kaplan–Meier S(t) è la solita funzione a gradini; l'RMST è l'area esatta dei suoi rettangoli da 0 a τ. La varianza è la somma di Greenwood integrata sui tempi di evento prima di τ:

```text
Var = Σ sui tempi di evento t < τ di  d(t) / [n(t) (n(t) − d(t))] · A(t)²
```

dove n(t) è il numero a rischio, d(t) gli eventi in t e A(t) l'area sotto S da t a τ. L'intervallo è RMST ± z · ES.

Con due gruppi:

* **Differenza** = confrontato − riferimento, ES = √(ES₁² + ES₂²), p dalla normale.
* **Rapporto** = confrontato / riferimento, con l'inferenza in scala logaritmica: ES(log rapporto) = √((ES₁/RMST₁)² + (ES₂/RMST₂)²).

Scambiando il riferimento la differenza cambia segno e il rapporto si inverte; i p restano uguali. I valori sono stati confrontati con un calcolo esatto in numeri razionali e con il pacchetto R `survRM2`.

## Risultati

I nomi dei fogli restano in inglese anche con l'interfaccia in italiano.

1. **RMST**: una riga per gruppo con N, eventi fino all'orizzonte, follow-up massimo, orizzonte, RMST, ES, intervallo e stato.
2. **RMST comparison** (con un Gruppo): una riga per la differenza e una per il rapporto, con stima, ES, scala, intervallo e p.
3. **Integration steps**: i rettangoli dell'area per ogni gruppo; la colonna Area somma all'RMST.
4. **Settings**: colonne, codici, orizzonte, livello, righe complete e metodi.

**Status** dice **OK**, oppure perché qualcosa è vuoto: **Zero variance** (nessun evento prima di τ, quindi niente intervallo), **Undefined ratio** (l'RMST di riferimento è 0), **Log inference unavailable** (l'RMST confrontato è 0).

Il grafico mostra la curva di Kaplan–Meier di ogni gruppo da 0 a τ con l'area sottostante ombreggiata e una linea tratteggiata in τ.

Se poi modifichi i dati e un gruppo non arriva più a τ, Trama conserva l'ultimo risultato segnato come non aggiornato e riapre il dialogo su **Orizzonte** con il nuovo massimo utilizzabile.

## Come leggere il risultato

* L'RMST risponde a "quanto tempo di sopravvivenza, in media, entro τ". Una differenza di 0,7 mesi su 12 mesi si spiega a chiunque.
* Gli intervalli sono asintotici e possono essere poco affidabili con pochi eventi.
* Non disponibili: aggiustamento per covariate, più di due gruppi, ingresso ritardato, pesi e rischi competitivi (per questi vedi [Rischi competitivi](competing-risks.md)).

## Bibliografia

Royston P, Parmar MKB. Restricted mean survival time: an alternative to the hazard ratio for the design and analysis of randomized trials with a time-to-event outcome. *BMC Med Res Methodol* 2013;13:152. [doi:10.1186/1471-2288-13-152](https://doi.org/10.1186/1471-2288-13-152)
