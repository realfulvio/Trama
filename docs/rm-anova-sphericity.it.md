# ANOVA a misure ripetute: correzioni della sfericità

[Indice delle guide](indice.md) · [English](rm-anova-sphericity.md)

Quando gli stessi soggetti sono misurati in più condizioni, i test F dell'ANOVA a misure ripetute presuppongono la **sfericità**: le differenze fra due condizioni qualsiasi hanno la stessa varianza. Nei dati reali spesso non è così, e allora i valori p non corretti sono troppo piccoli. Trama corregge i test con uno o due fattori entro i soggetti.

Apri **Confronto tra gruppi → ANOVA a misure ripetute** e nella scheda **Opzioni** scegli la **Correzione della sfericità**:

| Scelta | Quando usarla |
|---|---|
| **Nessuno** (predefinito) | Nessuna correzione. |
| **Geisser–Greenhouse** | La correzione più usata. Un po' conservativa. |
| **Huynh–Feldt** | Meno conservativa; utile con campioni piccoli, dove la stima di Greenhouse–Geisser tende a essere troppo bassa. |
| **Limite inferiore** | Il test più conservativo. Non dipende dai dati. |

![La scheda Opzioni con la correzione scelta](media/rm-sphericity/rm-sphericity-fields-it.png)

## Dati

Una riga per misura, in formato lungo: una colonna **Soggetto**, uno o due **Fattori** entro i soggetti (per esempio Visita e Condizione) e la **Risposta**.

Ogni correzione richiede un disegno completo: ogni soggetto deve avere esattamente un valore numerico in ogni combinazione dei livelli dei fattori. Non viene stimato nessun dato mancante. Se manca una cella, il dialogo resta aperto e indica il campo e il soggetto.

Per dati incompleti usa il modello misto (vedi [più sotto](#dati-incompleti-e-modello-misto)).

## Cosa fa la correzione

La correzione non cambia le somme dei quadrati, i quadrati medi né F. Moltiplica i due gradi di libertà di ogni test F per un fattore ε (epsilon), compreso fra 1/d e 1, dove d è il numero di contrasti dell'effetto (livelli − 1, o il prodotto per un'interazione). ε = 1 vuol dire dati sferici e test invariato; più ε è piccolo, più forte è la correzione. Il valore p si ricava poi dalla distribuzione F con i gradi di libertà corretti, di solito non interi.

Ogni effetto ha il suo ε: Visita, Condizione e la loro interazione sono corrette separatamente.

Come si stima ε, per un effetto con d contrasti e n soggetti:

* **Geisser–Greenhouse:** i dati di ogni soggetto si riducono a d punteggi di contrasto ortonormali per quell'effetto; S è la loro matrice di covarianza ed ε = (tr S)² / (d · tr S²).
* **Huynh–Feldt:** ε = (n·d·ε_GG − 2) / (d·(n − 1 − d·ε_GG)), la stessa formula usata da R. La stima può superare 1; in quel caso vale 1 e la colonna **Note** conserva il valore originale.
* **Limite inferiore:** ε = 1/d, quindi il test ha 1 e n − 1 gradi di libertà qualunque siano i dati.

Gradi di libertà non interi come 1,135 sono corretti: il p è calcolato esattamente con quelli. Non arrotondarli.

## Esempio: 5 soggetti, 3 visite, 3 condizioni

Il [progetto di esempio](examples/rm-two-way-sphericity.alab) contiene dati sintetici (45 righe) e l'analisi. Con Geisser–Greenhouse:

| Termine | SS | gdl | F | F df1 | F df2 | GG ε | p | p non corretto |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Visit | 572,93 | 2 | 123,06 | 1,959 | 7,836 | 0,9795 | 1,25e-06 | 9,82e-07 |
| Condition | 320,53 | 2 | 85,35 | 1,135 | 4,541 | 0,5677 | 3,72e-04 | 4,02e-06 |
| Visit:Condition | 19,73 | 4 | 1,232 | 2,586 | 10,345 | 0,6466 | 0,3418 | 0,3364 |

Visit è quasi sferico (ε ≈ 0,98) e il suo p si sposta pochissimo. Condition è lontano dalla sfericità (ε ≈ 0,57): lo stesso F di 85,35 è giudicato con 1,135 e 4,541 gradi di libertà invece di 2 e 8, e p diventa circa cento volte più grande.

Gli stessi dati con le quattro scelte:

| Termine | F | d | ε GG | ε HF | ε limite inf. | p non corretto | p GG | p HF | p limite inf. |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Visit | 123,1 | 2 | 0,9795 | 1 (stima 1,9096) | 0,5 | 9,82e-07 | 1,25e-06 | 9,82e-07 | 3,76e-04 |
| Condition | 85,35 | 2 | 0,5677 | 0,6418 | 0,5 | 4,02e-06 | 3,72e-04 | 1,70e-04 | 7,63e-04 |
| Visit:Condition | 1,232 | 4 | 0,6466 | 1 (stima 1,9332) | 0,25 | 0,3364 | 0,3418 | 0,3364 | 0,3292 |

Con soli cinque soggetti la stima di Huynh–Feldt supera 1 per due effetti, che quindi non vengono corretti. Per Condition corregge meno di Geisser–Greenhouse.

## Cose da sapere

* **Stimare ε non è un test di sfericità.** Trama non ha il test di Mauchly e non sceglie la correzione al posto tuo con regole come "Huynh–Feldt se ε supera 0,75". Scegli la correzione prima di guardare i p.
* **Un p corretto può essere più piccolo di quello non corretto** quando F è vicino a 1 o più piccolo, come per l'interazione qui sopra con il limite inferiore. Dipende dalla forma della distribuzione F.
* **Con un solo contrasto (due livelli) ε vale esattamente 1**: non c'è niente da correggere.
* **Huynh–Feldt può non essere definito** quando n − 1 − d·ε_GG è zero, per esempio con due soggetti. Quell'effetto ha allora ε, gradi di libertà e p vuoti, con una nota; gli altri effetti mantengono i loro numeri.
* Le correzioni riguardano i test F complessivi. Non aggiungono confronti multipli.

## Risultati

* **ANOVA**: SS, df, MS, F, F df1, F df2 e p per ogni effetto, con la sua riga d'errore (per esempio Participant:Visit). df sono i gradi di libertà della somma dei quadrati; F df1 e F df2 quelli del test corretto. Segue la colonna GG ε e, con Huynh–Feldt o Limite inferiore, Applied epsilon.
* **Sphericity**: una riga per effetto con numero di contrasti, GG ε, epsilon applicato, F, gradi di libertà corretti, p corretto e non corretto e una nota.

I nomi dei fogli e delle colonne dei risultati restano in inglese con entrambe le lingue dell'interfaccia.

## Dati incompleti e modello misto

Nella stessa scheda **Opzioni** puoi scegliere il metodo:

* **ANOVA a misure ripetute** usa la correzione della sfericità scelta e richiede un disegno completo.
* **Modello a effetti misti (REML)** usa tutte le misure disponibili, anche i soggetti incompleti. Per i gradi di libertà del denominatore scegli Kenward–Roger o Satterthwaite.
* **Automatico in base alla completezza delle misure** usa l'ANOVA con Geisser–Greenhouse quando il disegno è completo e passa a REML con Kenward–Roger quando manca un valore. I risultati dicono quale modello è stato adattato.

Il modello misto presuppone che la mancanza di un valore non dipenda dal valore stesso, una volta tenuto conto dei dati osservati. Se non è plausibile, le stime possono essere distorte.

Per disegni con fattori fra soggetti usa **Confronto tra gruppi → Modello a effetti misti (REML)**.

Con un solo fattore entro i soggetti ci sono due opzioni in più:

* **Mostra l’efficacia dell’appaiamento** verifica se appaiare le misure per soggetto è servito: un test F dei soggetti nell'ANOVA, o un test χ² della varianza dei soggetti nel modello misto.
* **Mostra il riepilogo a un fattore** aggiunge una tabella compatta con il test delle condizioni e il numero di soggetti, osservazioni e valori mancanti. Nell'ANOVA riporta anche l'R² della condizione, SS(condizione) / [SS(condizione) + SS(soggetto × condizione)].

## Verifiche

I risultati di Geisser–Greenhouse, Huynh–Feldt e limite inferiore sono stati confrontati con R 4.3.3 (`stats::anova.mlm`, `test = "Spherical"`) su un secondo insieme di dati sintetici (8 soggetti × 4 tempi × 3 dosi, `tests/data/rm_sphericity/`), con una differenza relativa sotto 10⁻⁷. L'esempio a cinque soggetti è stato controllato con le formule chiuse.
