# Confronto di due modelli lineari multipli

In **Regressione multipla**, scegli **Lineare** (senza pesi) e apri **Confronta**.
Attiva **Confronta con un secondo modello** e indica i predittori del secondo
modello, quali sono categorici e, se serve, le interazioni a due fattori tra di essi
oppure la sola intercetta. L’opzione è disattivata per impostazione iniziale; i
progetti precedenti restano invariati.

Entrambi i modelli sono calcolati sulle **stesse righe**: quelle complete per la
risposta e per tutte le colonne dei due disegni, con le esclusioni del foglio. La
scheda **Campione del confronto** riporta N e le righe escluse. Se il campione
comune è più piccolo di quello del fit principale, la tabella principale resta
coerente con le proprie righe e le stime del campione comune compaiono nelle schede
**Primo modello sul campione comune** e **Coefficienti del secondo modello**. Gli
stessi livelli hanno lo stesso significato nei due disegni: il riferimento è il
primo livello, in ordine alfabetico, tra le righe comuni
(scheda **Livelli di riferimento del confronto**). Una colonna può essere numerica
in un modello e categorica nell’altro.

**Confronto dei modelli** riporta, per ciascun modello, N, rango, gradi di libertà
residui, SSE, log-verosimiglianza, AICc e BIC. Il numero di parametri è
K = rango + 1, perché la varianza residua conta; AICc = −2 logL + 2K + 2K(K+1)/(N − K − 1) e
BIC = −2 logL + K ln N. Un AICc non definito (N − K − 1 non positivo) o un residuo nullo
lasciano vuote le celle interessate e ne indicano il motivo.

Il **test F parziale** compare solo se i disegni sono davvero annidati. Il confronto
usa lo spazio generato dalle colonne, non i nomi dei termini: se lo spazio di un
disegno contiene l’altro, il modello più piccolo è il ridotto e il più grande il
completo; F = ((SSE ridotto − SSE completo)/Δrango)/(SSE completo/gdl completo).
Disegni con lo stesso spazio sono identici (nessun test); disegni che non si
contengono a vicenda sono non annidati (indici, ma niente F). Colonne combinazione
lineare delle precedenti sono riportate come collinearità, con stima vuota, e non
creano falsi annidamenti.

Con i pesi il confronto non è disponibile: il fit resta valido e il foglio ne spiega
il motivo. Un errore nel secondo modello riapre il dialogo sul campo da correggere e
lascia leggibile l’ultima analisi confermata. I valori numerici sono verificati
contro R (`lm`, `logLik`, `AIC`, `BIC`, `anova`); i file di controllo sono in
`tests/data/ols-compare`. A schermo valgono le cifre del formato numerico dei
risultati; i valori memorizzati non sono arrotondati.

## English

In **Multiple regression**, choose **Linear** (unweighted) and open **Compare**. Turn on
**Compare with a second model**, choose the second model's predictors, which of them
are categorical, optional two-way interactions between them, or intercept only. The
option is off by default and older projects are unchanged.

Both models are fitted on the **same rows**, those complete for the response and for
every column of either design (worksheet exclusions respected). **Comparison sample**
shows N and the excluded rows; when the shared sample is smaller than that of the
confirmed fit, the main tables keep their own rows and the shared-sample estimates are
on their own sheets. **Model comparison** reports rank, residual df, SSE, log-likelihood,
AICc and BIC with K = rank + 1. The partial F test appears only when the column spaces
are nested; identical designs, non-nested designs, aliased columns, a zero residual and
a full model without residual df are named instead of given a spurious F. With weights
the comparison is unavailable and the fit is unchanged. Expected values come from R
(`tests/data/ols-compare`).
