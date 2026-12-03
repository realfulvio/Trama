# ANCOVA con medie aggiustate

[Indice delle guide](indice.md) · [English](ancova-090.en.md)

Usa **Confronto tra gruppi → ANCOVA (medie aggiustate)** quando confronti dei gruppi su una risposta numerica ma i gruppi partono da valori diversi di un'altra grandezza che la influenza, la **covariata**. Per esempio: tre diete confrontate sul peso finale, con soggetti che non avevano tutti lo stesso peso iniziale. L'ANCOVA confronta i gruppi **allo stesso valore della covariata**, invece di confrontare le medie grezze.

Questa pagina riguarda l'ANCOVA con un fattore e una covariata. Per più fattori, due covariate o interazioni con le covariate usa l'**ANOVA multifattoriale** con le covariate: vedi [ANCOVA estesa](ancova-estesa.md).

## Dati

Tre colonne nello stesso foglio, una riga per osservazione:

| Campo | A cosa serve |
|---|---|
| Risposta | La grandezza da confrontare. Numerica. |
| Covariata | La grandezza di cui tenere conto. Numerica. |
| Gruppo | L'etichetta del gruppo. Testo o numeri; `1`, `1.0` e `"1"` restano gruppi distinti se nel foglio sono diversi. |

Le righe con una cella vuota o esclusa in uno dei tre campi restano fuori. Testo o valori infiniti in Risposta o Covariata sono un errore, e il dialogo indica il campo.

Servono da 2 a 12 gruppi, almeno 3 osservazioni complete per gruppo e, in ogni gruppo, almeno due valori diversi della covariata. Il limite è 50.000 osservazioni.

## Esempio

Peso finale (kg) di 15 soggetti con tre diete, con il peso iniziale come covariata:

| Dieta | Peso iniziale | Peso finale |
|---|---:|---:|
| A | 20, 24, 28, 32, 36 | 31, 34, 38, 41, 43 |
| B | 26, 30, 34, 38, 42 | 40, 42, 47, 49, 53 |
| C | 18, 22, 27, 30, 35 | 30, 31, 36, 39, 41 |

Le medie grezze del peso finale sono 37,4 (A), 46,2 (B) e 35,4 (C): B sembra avanti di 8,8 kg su A. Ma il gruppo B partiva anche più pesante (media 34 contro 28). Con **Modello delle pendenze = Comune** e X di riferimento vuota (la media della covariata, 29,4667):

| Dieta | Media aggiustata | ES | IC 95% |
|---|---:|---:|---|
| A | 38,527 | 0,371 | 37,711 – 39,344 |
| B | 42,715 | 0,403 | 41,828 – 43,602 |
| C | 37,757 | 0,384 | 36,913 – 38,602 |

La pendenza comune è 0,769: ogni kg di peso iniziale vale circa 0,77 kg di peso finale. A parità di peso iniziale B supera A di 4,19 kg (IC 95% da 2,95 a 5,43, p di Holm 0,000026), cioè meno della metà della differenza grezza. A e C non differiscono in modo netto (0,77 kg, p 0,17). Il test delle pendenze uguali dà F = 0,768 con 2 e 9 gdl, p = 0,49: nulla fa pensare che le rette abbiano pendenze diverse.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Modello delle pendenze | **Comune** (predefinito): una sola pendenza per tutti i gruppi. **Per gruppo**: ogni gruppo ha la sua. |
| X di riferimento | Il valore della covariata a cui si confrontano i gruppi. Vuoto vuol dire la media di tutti i valori completi della covariata. La virgola decimale va bene. |
| Dominio del riferimento | **Intervallo comune** (predefinito): il riferimento deve cadere nell'intervallo di covariata che tutti i gruppi hanno osservato. **Consenti estrapolazione**: può uscirne, e le medie lo segnalano. |
| Confronti | **Tutte le coppie** (predefinito), **Contro il controllo** o **Nessuno**. |
| Gruppo di controllo | Compare solo con **Contro il controllo**. |
| Correzione | **Holm** (predefinita), **Bonferroni** o **Nessuna**, per i p dei confronti. |
| Livello di confidenza (%) | Predefinito 95. |
| Grafico | **Rette adattate** (predefinito), **Medie aggiustate** o **Residui**. |

**Comune o per gruppo?** Con la pendenza comune la differenza fra due gruppi è la stessa a ogni valore della covariata, e la media aggiustata la riassume bene. Con le pendenze per gruppo le rette non sono parallele: la differenza cambia lungo la covariata e la media aggiustata vale solo alla X di riferimento scelta. Trama calcola sempre il test delle pendenze uguali ma non sceglie il modello al posto tuo: la scelta va fatta guardando il disegno dello studio e il grafico, non solo il p.

## Come si calcola

Con z = X − Xᵣ (la covariata centrata sul riferimento), il modello è una regressione lineare con un'intercetta per gruppo:

| Modello | Retta del gruppo j |
|---|---|
| Comune | Y = aⱼ + b · z |
| Per gruppo | Y = aⱼ + bⱼ · z |

In entrambi i casi la media aggiustata del gruppo j è aⱼ, cioè il valore della sua retta in Xᵣ. La stima è ai minimi quadrati ordinari.

**Test** (foglio **ANCOVA tests**):

* **Equal slopes**: test F che confronta il modello comune con quello per gruppo, con k − 1 gradi di libertà al numeratore per k gruppi.
* **Groups at reference**: test F che i gruppi abbiano la stessa media aggiustata in Xᵣ, nel modello scelto.

**Confronti.** Ogni confronto è la differenza **Primo − Secondo** fra due medie aggiustate, con errore standard dalla covarianza completa dei coefficienti, intervallo t al livello scelto e p. Gli intervalli sono **puntuali**: non sono corretti per i confronti multipli. La correzione di Holm o Bonferroni si applica solo ai p.

**Adattamento esatto.** Se i residui sono praticamente nulli (somma dei quadrati residua non oltre 10⁻¹² volte quella totale), Trama li tratta come zero: errori standard 0, intervalli, t, F e p vuoti, stato **Exact fit**.

## Risultati

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano.

* **ANCOVA model**: N, gruppi, gradi di libertà residui, RSS, MSE, X di riferimento, intervallo comune della covariata, modello e una nota.
* **ANCOVA tests**: F, gradi di libertà, p e stato dei due test.
* **Adjusted means**: per ogni gruppo N, media aggiustata, ES, intervallo, pendenza e **Extrapolated** se il riferimento è fuori dai valori osservati in quel gruppo.
* **ANCOVA contrasts**: i confronti, con p grezzo e corretto. Non c'è con **Confronti = Nessuno**.
* **ANCOVA fitted**: per ogni osservazione usata la riga d'origine, il valore osservato, quello adattato e il residuo.

## Grafici

* **Rette adattate**: i punti di ogni gruppo, la sua retta sull'intervallo di covariata che ha osservato, un rombo sulla media aggiustata e una linea tratteggiata alla X di riferimento. Se un gruppo non arriva al riferimento, la retta prosegue punteggiata fino a lì.
* **Medie aggiustate**: le medie con il loro intervallo; un marcatore vuoto indica un gruppo estrapolato.
* **Residui**: residui contro valori adattati, uno stile per gruppo.

## Come leggere il risultato

* Il modello presuppone osservazioni indipendenti, un legame lineare fra covariata e risposta in ogni gruppo e la stessa varianza dell'errore in tutti i gruppi. Il grafico dei residui aiuta a giudicarlo; non è un test.
* La covariata dovrebbe essere misurata prima del trattamento, o comunque non esserne influenzata. Se il trattamento cambia anche la covariata, aggiustare per essa toglie una parte dell'effetto che vuoi misurare.
* Se i gruppi occupano zone diverse della covariata e si sovrappongono poco, le medie aggiustate dipendono dalle rette prolungate oltre i dati. Per questo il riferimento, di base, deve stare nell'intervallo comune.
* Con pendenze diverse, riporta sempre la X di riferimento insieme alle differenze: a un altro valore della covariata le differenze cambiano.
