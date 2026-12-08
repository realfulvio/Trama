# Trama 0.137.0 beta

## Italiano

- **Trasformazioni XY.** In **Analisi → Trasforma valori XY…** puoi usare logit, probit, rango, z-score e altre funzioni matematiche. Il rumore gaussiano è riproducibile con il seme salvato. Puoi scegliere un coefficiente Y per serie.
- **Formule personalizzate.** Scrivi formule per X e Y con le variabili X, Y e K. Le formule Y usano la X trasformata. Quando una formula X dipende da Y, Trama usa la media delle repliche presenti e produce un blocco di righe per serie.
- **Incertezze XY.** Le trasformazioni affini riscalano SD e SEM. Puoi anche trasformare i limiti esistenti o calcolare prima un intervallo t da SD, SEM o CV e dalla numerosità. Il metodo per gli intervalli richiede una formula monotona tra gli estremi. I valori non calcolabili restano vuoti.

## English

- **XY transformations.** Use **Analyze → Transform XY values…** for logit, probit, ranks, z-scores and other mathematical functions. Gaussian noise is reproducible with the saved seed. You can set a separate Y coefficient for each series.
- **Custom formulas.** Write formulas for X and Y with the variables X, Y and K. Y formulas use the transformed X values. When an X formula depends on Y, Trama uses the mean of the available replicates and produces one block of rows per series.
- **XY uncertainty.** Affine transformations rescale SD and SEM. You can also transform existing limits or first compute a t interval from SD, SEM or CV and the sample size. The interval method requires a monotone formula between the endpoints. Undefined values remain blank.
