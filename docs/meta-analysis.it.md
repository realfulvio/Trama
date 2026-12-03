# Meta-analisi delle stime

[Indice delle guide](indice.md) · [English](meta-analysis.md)

Usa **Esplorazione e sintesi dei dati → Meta-analisi delle stime** quando hai una stima dell'effetto e il suo errore standard per ciascuno di più studi indipendenti e vuoi un effetto complessivo: **qual è l'effetto d'insieme, quanto è preciso e quanto gli studi sono in disaccordo?**

Per spiegare le differenze fra gli studi con variabili a livello di studio (dose, anno, popolazione) usa la [meta-regressione](meta-regression.md). Il vecchio **Forest plot** fra i grafici disegna solo intervalli che hai già; questa analisi calcola la stima combinata e disegna il proprio forest plot.

## Dati

Una riga per studio, nella pagina **Studi**:

| Campo | A cosa serve |
|---|---|
| Studio | Etichette facoltative; una vuota diventa *Row n*. |
| Stima | L'effetto di ogni studio. La virgola decimale va bene. |
| Errore standard | Il suo errore standard, maggiore di 0. |
| Misura | **Differenza** (differenza di medie, differenza di rischi, valori già in scala logaritmica…) o **Rapporto** (odds ratio, rischio relativo, hazard ratio). |

Con **Rapporto** inserisci i rapporti così come sono (per esempio `1,25`, non il suo logaritmo) e come errore standard l'**ES di ln(rapporto)**; l'etichetta del campo cambia per ricordarlo. Il calcolo avviene in scala logaritmica e i risultati tornano come rapporti.

Le righe con stima o ES vuoti o esclusi restano fuori e vengono contate. Da 2 a 200 studi.

## Opzioni

Nella pagina **Modello e risultati**:

| Campo | A cosa serve |
|---|---|
| Modello di sintesi | **Effetto comune**: un solo effetto vero condiviso da tutti gli studi, pesi 1/ES². **Effetti casuali (Paule–Mandel)**: gli effetti veri variano fra gli studi con varianza τ², pesi 1/(ES² + τ²). |
| Intervallo (effetti casuali) | Con effetti casuali: **Knapp–Hartung modificato** (predefinito) o **Normale**. |
| Livello di confidenza (%) | Predefinito 95. |
| Intervallo di predizione | Con effetti casuali: dove cadrebbe probabilmente l'effetto di un nuovo studio. Spento di base. |
| Omissione di uno studio alla volta | Ripete l'analisi togliendo uno studio per volta. |
| Mostra il grafico | Il forest plot (attivo di base). |

**Effetto comune o effetti casuali?** Se gli studi differiscono per popolazione, dose o disegno, probabilmente differiscono anche gli effetti veri, e il modello a effetti casuali è la scelta onesta. Quello a effetto comune risponde a una domanda più stretta: l'effetto in questi studi, supponendo che misurino tutti la stessa cosa.

## Esempio

Quattro studi con stime 0,2, 0,6, 1,0 e 1,4, ciascuno con ES 0,2:

| | Effetto comune | Effetti casuali, Knapp–Hartung modificato |
|---|---|---|
| Stima | 0,8 | 0,8 |
| ES | 0,1 | 0,258 |
| IC 95% | da 0,604 a 0,996 | da −0,022 a 1,622 |
| Q (3 gdl), p | 20, 0,00017 | 20, 0,00017 |
| I² | 85% | 85% |
| τ² | | 0,227 |
| Intervallo di predizione 95% | | da −1,530 a 3,130 |

Gli studi sono in disaccordo molto più di quanto spieghino i loro errori standard (I² = 85%). Il modello a effetto comune lo ignora e dà un intervallo stretto; quello a effetti casuali è più largo e comprende lo 0. L'intervallo di predizione è ancora più largo: un nuovo studio potrebbe trovare di tutto, da un effetto negativo a uno grande.

## Come si calcola

* **Q di Cochran** = Σ wᵢ (yᵢ − m)² con wᵢ = 1/ESᵢ² e k − 1 gradi di libertà. Il suo p verifica se gli studi sono in disaccordo più del caso; non è il p dell'effetto combinato. **I²** = max(0, 1 − (k − 1)/Q), la quota di variabilità dovuta a differenze reali fra gli studi.
* **τ² (Paule–Mandel)**: il valore che rende Q uguale a k − 1 con i pesi a effetti casuali; 0 quando Q è già sotto k − 1.
* **Knapp–Hartung modificato**: l'ES è √(max(1, q\*) / Σwᵢ), con q\* = Q(τ²)/(k − 1), e l'intervallo usa t con k − 1 gdl. Non è mai più stretto dell'intervallo normale. **Normale** usa √(1/Σwᵢ) e il quantile della normale.
* **Intervallo di predizione**: m ± t(k − 2) · √(τ² + ES²), da 3 studi in su.

## Risultati

I nomi dei fogli restano in inglese anche con l'interfaccia in italiano.

1. **Studies**: ogni studio con stima, ES, intervallo e peso (%).
2. **Pooled**: numero di studi, righe omesse, modello, metodo dell'intervallo, stima, ES (in scala logaritmica per i rapporti), intervallo e intervallo di predizione.
3. **Heterogeneity**: Q, gdl, p, I² e τ².
4. **Leave one out** (se richiesto): il risultato combinato senza ciascuno studio a turno.

Il forest plot mostra ogni studio con un quadrato proporzionale al suo peso e il suo intervallo, il rombo della stima combinata, l'intervallo di predizione su una riga a parte e una linea tratteggiata di effetto nullo a 0 (o a 1 per i rapporti, su asse logaritmico).

## Come leggere il risultato

* Gli studi devono essere indipendenti: più stime dello stesso studio non si possono inserire come righe separate.
* Con pochi studi τ² è molto incerto. Con 2 studi l'intervallo di Knapp–Hartung usa t con 1 grado di libertà ed è molto largo.
* Una meta-analisi combina ciò che è stato pubblicato. Non può correggere per gli studi mai pubblicati; i test per il bias di pubblicazione non sono inclusi.

## Bibliografia

Paule RC, Mandel J. Consensus values and weighting factors. *J Res Natl Bur Stand* 1982;87:377–385. [doi:10.6028/jres.087.022](https://doi.org/10.6028/jres.087.022)

Knapp G, Hartung J. Improved tests for a random effects meta-regression with a single covariate. *Stat Med* 2003;22:2693–2710. [doi:10.1002/sim.1482](https://doi.org/10.1002/sim.1482)
