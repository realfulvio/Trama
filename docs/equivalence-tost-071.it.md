# Test di equivalenza (TOST)

[Indice delle guide](indice.md) · [English](equivalence-tost-071.md)

Usa **Confronto tra gruppi → Test di equivalenza (TOST)** quando vuoi dimostrare che una differenza è **abbastanza piccola da non contare**, per esempio che un nuovo strumento legge come quello vecchio. Un test t non significativo non lo dimostra: dice solo che una differenza non si è vista, il che può voler dire semplicemente pochi dati.

Prima di guardare i dati dichiari una **zona di equivalenza**: di quanto la differenza può scendere sotto e salire sopra lo zero restando trascurabile. Il test verifica poi se tutto l'intervallo della differenza sta dentro quella zona.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Disegno | **Un campione** (predefinito): una colonna contro un valore fisso. **Appaiato**: due colonne misurate sugli stessi soggetti. **Student**: due gruppi indipendenti con varianza comune. **Welch**: due gruppi indipendenti con varianze separate. |
| Risposta, Riferimento | Solo con Un campione. La differenza è media(Risposta) − Riferimento. |
| Prima variabile, Seconda variabile | Gli altri disegni. La differenza è sempre **Prima − Seconda**. |
| Margine inferiore, Margine superiore | La zona, nelle unità della differenza, con inferiore < 0 < superiore. Non devono essere simmetrici. Partono entrambi da 0, quindi l'analisi non parte finché non li imposti. |
| Alfa | Predefinito 0,05. L'intervallo mostrato ha livello 1 − 2·Alfa, cioè 90% con Alfa 0,05. |

I margini vengono dalla questione scientifica, non dai dati: una differenza accettabile in una misura clinica, una tolleranza di una specifica. Trama non ne propone. Sceglili prima dell'esperimento e riportali nel resoconto.

Con Appaiato si usano solo le righe con entrambi i valori; con Student e Welch le celle vuote si tolgono da ciascuna colonna separatamente.

## Esempio

Dodici campioni misurati con uno strumento nuovo e uno standard (disegno Appaiato). La differenza media Nuovo − Standard è 0,575, con ES 0,126 e intervallo al 90% da 0,348 a 0,802.

| Zona | p inferiore | p superiore | p TOST | Conclusione |
|---|---:|---:|---:|---|
| da −2 a 2 | 2,2 · 10⁻¹⁰ | 1,1 · 10⁻⁷ | 1,1 · 10⁻⁷ | **Equivalent** |
| da −0,5 a 0,5 | 0,000002 | 0,718 | 0,718 | **Not demonstrated** |

Lo strumento nuovo legge un po' più alto e l'intervallo esclude lo zero: un normale test t appaiato chiamerebbe la differenza significativa. Eppure, se ±2 unità non contano per l'uso previsto, i due strumenti sono equivalenti. Se il limite è ±0,5, l'intervallo supera 0,5 e l'equivalenza non è dimostrata. Stessi dati, due risposte: decide la zona.

## Come si calcola

Con differenza *d*, errore standard *es* e gradi di libertà *ν* (n − 1 per Un campione e Appaiato; n₁ + n₂ − 2 per Student; Welch–Satterthwaite per Welch), i due test unilaterali sono:

| Test | Ipotesi nulla | t | p |
|---|---|---|---|
| Inferiore | *d* ≤ margine inferiore | (*d* − inferiore) / *es* | P(T ≥ t) |
| Superiore | *d* ≥ margine superiore | (*d* − superiore) / *es* | P(T ≤ t) |

p TOST è il maggiore dei due. L'intervallo è *d* ± t(1 − Alfa, *ν*) · *es*. Il risultato è **Equivalent** quando entrambi i p sono sotto Alfa e l'intervallo sta tutto dentro la zona; altrimenti è **Not demonstrated**. "Non dimostrata" non vuol dire che i gruppi siano diversi: i dati non bastano a mostrare l'equivalenza con questa zona.

## Risultati

I nomi dei fogli e le conclusioni restano in inglese anche con l'interfaccia in italiano.

* **Equivalence summary**: una riga con disegno, etichette, N, differenza, ES, gdl, margini, Alfa, l'intervallo, i due t e p, p TOST, conclusione e stato.
* **Equivalence tests**: le due ipotesi nulle scritte per esteso, con statistica, gdl, p e se ciascuna è respinta.
* **Data used**: i valori entrati nel test, con la riga d'origine (con Appaiato anche le differenze).
* **Settings**: disegno, margini, Alfa e la regola di decisione.

Il grafico mostra la stima con il suo intervallo, i due margini come linee tratteggiate, la zona come fascia ombreggiata e la linea dello zero. Il titolo ripete la conclusione della tabella.

Quando l'errore standard è zero o i numeri non sono rappresentabili, il risultato dice **Inference unavailable** con il motivo, e p e intervallo restano vuoti.

## Come leggere il risultato

* La conclusione vale quanto i margini. Margini stretti scelti dopo aver visto i dati, o larghi al punto da rendere tutto equivalente, tolgono senso al test.
* Valgono le condizioni del test t: osservazioni indipendenti e differenze (o medie) circa normali.
* Per la non inferiorità (conta un solo lato) o l'equivalenza di rapporti questa analisi non è lo strumento giusto.

## Bibliografia

Schuirmann DJ. A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability. *J Pharmacokinet Biopharm* 1987;15:657–680. [doi:10.1007/BF01068419](https://doi.org/10.1007/BF01068419)
