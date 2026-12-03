# Varianze uguali nell'ANOVA a una via

[Indice delle guide](indice.md) · [English](variance-assumptions-070.md)

L'ANOVA a una via ordinaria presuppone che tutti i gruppi abbiano la stessa varianza. **Confronto tra gruppi → ANOVA a una via**, con **Metodo** impostato su **Ordinaria**, può verificarlo con due test nella scheda **Diagnostica/Assunzioni**. Sono spenti di base.

| Campo | A cosa serve |
|---|---|
| Test di Brown–Forsythe sulle varianze | Il test di Levene centrato sulla mediana di ogni gruppo. Robusto: funziona bene anche con dati non normali. |
| Test di Bartlett sulle varianze | Più potente con dati normali, ma reagisce anche alla non normalità: un p piccolo può voler dire "non normale" più che "varianze diverse". |
| Alfa del test delle varianze | Predefinito 0,05. Decide solo la colonna **Decision**. |

La scheda c'è solo con il metodo **Ordinaria**. **Welch** e **Welch e Brown–Forsythe** non presuppongono varianze uguali, quindi non hanno bisogno dei test e ignorano questi campi.

Il test chiamato qui Brown–Forsythe riguarda le **varianze**. Non è il test di Brown–Forsythe sulle **medie** offerto come metodo (**Welch e Brown–Forsythe**), che ha gli stessi autori.

## Esempio

Tre gruppi con dispersioni molto diverse:

| Gruppo | Valori | DS |
|---|---|---:|
| A | 1; 2; 2,5; 3; 4; 5 | 1,43 |
| B | 2; 2,4; 2,7; 3,1; 3,4; 3,8; 4,2 | 0,78 |
| C | 0; 3; 5; 8; 11 | 4,28 |

| Test | Statistica | gdl | p | Decisione a 0,05 |
|---|---:|---|---:|---|
| Brown–Forsythe (median Levene) | 5,798 | 2 e 15 | 0,0136 | Reject |
| Bartlett | 12,976 | 2 | 0,0015 | Reject |

Entrambi i test dicono che le varianze sono diverse: il gruppo C è molto più disperso. L'ANOVA ordinaria (F = 1,79, p = 0,20) qui non è affidabile; l'ANOVA di Welch, che non richiede varianze uguali, dà F = 0,71 con 2 e 7,08 gdl, p = 0,53.

## Come si calcola

* **Brown–Forsythe**: per ogni valore, la distanza assoluta dalla mediana del suo gruppo; poi un'ANOVA a una via ordinaria su quelle distanze. F con k − 1 e N − k gradi di libertà.
* **Bartlett**: confronta il logaritmo della varianza comune con i logaritmi delle varianze dei gruppi; chi quadrato con k − 1 gradi di libertà.

## Risultati

I due fogli compaiono solo se almeno un test è attivo. I nomi dei fogli restano in inglese anche con l'interfaccia in italiano.

* **Variance assumptions**: una riga per test scelto, con statistica, gradi di libertà (Bartlett ne ha uno solo), p, alfa, **Decision** (*Reject* quando p è sotto alfa, *Do not reject* altrimenti) e un motivo (**Reason**) quando il test non si può calcolare.
* **Variance groups**: per ogni gruppo N, media, mediana, DS e la media delle distanze assolute dalla mediana.

Un gruppo con meno di due valori rende entrambi i test non disponibili (*NA*), e il motivo lo nomina; un gruppo con varianza zero rende non disponibile Bartlett. L'ANOVA viene calcolata comunque.

## Come leggere il risultato

* Non scegliere fra ANOVA ordinaria e Welch solo da questi p. Con gruppi piccoli i test non vedono differenze reali; con gruppi grandi segnalano differenze troppo piccole per contare. Molti usano semplicemente Welch quando i gruppi hanno numerosità diverse.
* Guarda il foglio **Variance groups**: un rapporto di più di circa 2 fra la DS più grande e la più piccola merita attenzione, qualunque sia il p.
* "Do not reject" non dimostra che le varianze siano uguali.

## Bibliografia

Brown MB, Forsythe AB. Robust tests for the equality of variances. *J Am Stat Assoc* 1974;69:364–367. [doi:10.1080/01621459.1974.10482955](https://doi.org/10.1080/01621459.1974.10482955)

Bartlett MS. Properties of sufficiency and statistical tests. *Proc R Soc Lond A* 1937;160:268–282. [doi:10.1098/rspa.1937.0109](https://doi.org/10.1098/rspa.1937.0109)
