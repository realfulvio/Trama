# MANOVA

Scegli **Analizza → MANOVA…** (nella finestra delle analisi è in **Confronto tra gruppi**, subito dopo ANCOVA) per verificare se da due a dieci risposte numeriche, considerate insieme, cambiano tra i livelli di uno o due fattori fissi, con al massimo due covariate. Ogni termine del modello ha un solo test multivariato, invece di un'ANOVA per ogni risposta.

Il foglio viene solo letto: l'analisi non modifica nessuna cella.

## Un esempio

`docs/examples/MANOVA.alab` contiene i due fogli usati qui sotto (origine `tests/data/manova/dati/`) e tre analisi già impostate.

Il foglio `fattoriale` ha 45 righe: un identificativo `id`, due fattori `Gruppo` (G1, G2, G3) e `Regime` (R1, R2), una covariata `Dose` e tre risposte `R1`, `R2`, `R3`. La riga 15 (`M015`) non ha `R3`, quindi resta fuori da ogni analisi che usa `R3` e compare tra le righe omesse come "R3: vuota". Restano 44 righe.

Con Risposte = R1, R2, R3, Fattore A = Gruppo, Fattore B = Regime, interazione spuntata e Covariate = Dose, il modello è `R1, R2, R3 ~ Gruppo + Regime + Dose + Gruppo:Regime`, con 37 gradi di libertà residui. La traccia di Pillai–Bartlett di ciascun termine:

| Termine | Gdl | Pillai | F approssimata | Gdl num. | Gdl den. | p |
|---|---|---|---|---|---|---|
| Gruppo | 2 | 0,83014427308227678 | 8,51535026736500988 | 6 | 72 | 5,3939467498e-07 |
| Regime | 1 | 0,58922195136906197 | 16,73472115225385792 | 3 | 35 | 6,5214298134e-07 |
| Dose | 1 | 0,60085791512268083 | 17,56269076942666985 | 3 | 35 | 3,9794936426e-07 |
| Gruppo:Regime | 2 | 0,43461807944389336 | 3,33172172543932765 | 6 | 72 | 0,00594667135496022 |

Con il solo fattore A (niente fattore B, niente covariata) Pillai per `Gruppo` vale 0,76304877404527549, F = 8,22504836121113314 con 6 e 80 gradi di libertà.

Il foglio `collineari` aggiunge una colonna `Doppio_R1` uguale al doppio di `R1`. Se si spuntano R1, R2 e Doppio_R1 come risposte, l'analisi viene rifiutata: il messaggio nomina le due risposte dipendenti e la finestra si riapre sull'elenco Risposte, senza risultato.

I valori di riferimento sono in `tests/data/manova/atteso.csv` (calcolati con R da `oracolo.R`); `verifica.py` confronta con essi un'esportazione del foglio dei test. `oracolo_casi.R` aggiunge i casi senza covariate, additivo, con l'ordine delle risposte invertito, con le unità riscalate e a un fattore con covariata.

## Dati

Pagina **Dati**:

| Campo | Significato |
|---|---|
| Risposte (in ordine) | Spunta da 2 a 10 colonne numeriche. Le tabelle seguono l'ordine di questo elenco; **Su** e **Giù** spostano la riga selezionata. Una colonna usata come covariata non può essere anche una risposta: spuntarla in un elenco la toglie dall'altro. |
| Identificativo di riga (facoltativo) | Una colonna che dà un nome a ogni riga, copiata nel foglio delle righe omesse. |

Sotto i campi un'anteprima legge il foglio e dice quante righe entrano nell'analisi, quante righe complete ha ogni cella dei fattori, le combinazioni rimaste senza righe complete, le prime righe omesse e il modello.

Una riga è un'osservazione. Una riga entra nell'analisi solo se ogni risposta, fattore e covariata scelti è valido: una cella vuota, esclusa, non numerica o non finita lascia fuori la riga, e il foglio **MANOVA: righe omesse** la elenca con il motivo (per esempio "R3: vuota" o "Dose: esclusa"). I filtri di vista cambiano solo le righe mostrate; l'analisi legge tutto il foglio e le sue esclusioni.

## Modello

Pagina **Modello**:

| Campo | Predefinito | Significato |
|---|---|---|
| Fattore A | proposto | Un fattore fisso con almeno 2 livelli (al massimo 50). La finestra propone le prime colonne di testo con valori ripetuti. |
| Fattore B (facoltativo) | proposto | Un secondo fattore fisso, oppure Nessuno. Deve essere una colonna diversa. |
| Interazione A × B | spuntata | Solo con due fattori. Con l'interazione ogni combinazione di livelli deve avere almeno una riga completa; senza, il modello è additivo. |
| Covariate (facoltative, fino a 2) | nessuna | Colonne numeriche, inserite in modo additivo e centrate sulla media delle righe usate (il centro è riportato nelle impostazioni). |
| Statistica del test | Traccia di Pillai–Bartlett | Pillai–Bartlett, lambda di Wilks, Hotelling–Lawley, radice massima di Roy, oppure tutte e quattro. |
| Matrici E e H | Non mostrate | Aggiunge un foglio con E e la H di ciascun termine, come somme dei quadrati e dei prodotti oppure divise per i loro gradi di libertà. |

I livelli sono distinti per valore e tipo: il testo `1` e il numero 1 sono due livelli diversi, 1 e 1,0 sono lo stesso livello.

Se si cambia solo la statistica o le matrici, Trama riusa l'adattamento già calcolato: le matrici non vengono ricalcolate.

## Metodo

Le risposte vengono adattate insieme con i minimi quadrati ordinari sulle righe complete. I fattori usano contrasti a somma zero (livello j meno l'ultimo livello); le colonne dell'interazione sono i prodotti delle colonne dei fattori.

Ogni termine si verifica confrontando il modello completo con il modello senza le colonne di quel termine, tenendo tutte le altre, anche quando c'è l'interazione (il consueto confronto di tipo III). E è la matrice residua del modello completo, H l'aumento della matrice residua quando si toglie il termine. Le radici di E⁻¹H si ottengono dal fattore di Cholesky di E, ricavato da una decomposizione QR del disegno e delle risposte, e da sistemi triangolari; non si costruisce mai una matrice di tutte le righe contro tutte le righe. Con p risposte, q gradi di libertà del termine e radici λ:

| Statistica | Valore |
|---|---|
| Pillai–Bartlett | V = Σ λ/(1 + λ) |
| Wilks | Λ = Π 1/(1 + λ) |
| Hotelling–Lawley | U = Σ λ |
| Roy | θ = max λ |

Le approssimazioni F sono quelle di R `summary.manova` e `anova.mlm` (F di Rao per Wilks). Per Roy con q > 1, F è un limite superiore e p un limite inferiore: lo dice la colonna Nota. Quando un'approssimazione non ha gradi di libertà al denominatore positivi, o non è definita per quei gradi di libertà, la statistica compare comunque e F, gradi di libertà e p restano vuoti, con il motivo nella colonna Nota della stessa riga. Un p più piccolo di 5e-324, il minimo numero rappresentabile in doppia precisione, compare come 0 e la Nota lo dice.

### Quando l'analisi si ferma

L'analisi si ferma con un messaggio sul campo da correggere, e non pubblica nulla, quando:

- una risposta è costante sulle righe usate, oppure le risposte sono linearmente dipendenti dopo il modello (E sarebbe singolare): **Risposte**;
- un fattore ha meno di 2 livelli sulle righe usate, oppure più di 50: il campo del fattore;
- con l'interazione, una combinazione di livelli non ha righe complete; senza interazione, i due fattori sono confusi tra loro: **Interazione A × B** o **Fattore B**;
- una covariata è costante o è una combinazione dei fattori: **Covariate**;
- i gradi di libertà residui sono meno del numero di risposte: **Risposte**.

I controlli di rango usano una QR con pivot delle colonne riportate a lunghezza unitaria e i valori singolari delle risposte residue scalate allo stesso modo, con tolleranza relativa 1e-9: moltiplicare una risposta o una covariata per una costante non cambia l'esito.

## Risultati

| Foglio | Contenuto |
|---|---|
| MANOVA: test multivariati | Una riga per termine e statistica: gradi di libertà del termine, valore, F approssimata, gradi di libertà al numeratore e al denominatore, p, nota. |
| MANOVA: medie e dispersione per cella | Per ogni cella dei fattori e ogni risposta: n, media e deviazione standard, poi le stesse grandezze su tutte le righe usate. |
| MANOVA: matrici E e H | Solo se richiesto: E e la H di ciascun termine, una riga per risposta con la sua unità (presa da un `(unità)` o `[unità]` finale nel nome della colonna). |
| MANOVA: righe omesse | Riga di origine, identificativo e motivo di ogni riga lasciata fuori. |
| MANOVA: impostazioni | Risposte, fattori, covariate e loro centro, livelli, righe usate, gradi di libertà residui, tipo di test, contrasti, approssimazioni, controllo di rango e riferimenti. |

Ogni cifra dei valori memorizzati è visibile e **Copia** le prende tutte. L'analisi viene salvata nel progetto `.alab` e ricalcolata quando cambiano i dati; **Annulla** durante il calcolo lascia il risultato precedente.

## Cosa non fa

Misure ripetute, effetti casuali, confronti post hoc, grafici diagnostici, interazioni con le covariate, più di due fattori.

## Riferimenti

Rencher A. C., Christensen W. F. *Methods of Multivariate Analysis*, 3ª ed. Wiley 2012, capitolo 6. R Core Team, `stats::summary.manova` e `stats::anova.mlm`.
