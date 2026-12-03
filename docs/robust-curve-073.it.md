# Adattamento robusto di curve

[Indice delle guide](indice.md) · [English](robust-curve-073.md)

Usa **Regressione e curve → Adattamento robusto di curve** quando alcuni punti stanno lontani dagli altri e non vuoi che tirino la curva. Nei minimi quadrati ordinari ogni punto pesa allo stesso modo, quindi un solo valore anomalo può piegare tutta la curva. Il fit robusto dà meno peso ai punti lontani dalla curva, mentre tutte le osservazioni restano nel foglio, nelle tabelle e nel grafico.

![Fit robusto e fit ordinario sugli stessi dati](media/robust-curve-073.png)

## Dati

Una colonna X, una o più colonne Y e, se serve, una colonna Gruppo. Ogni colonna Y e ogni livello del gruppo hanno un fit separato, sulle proprie coppie (X, Y) complete. I limiti sono 24 fit, 12 parametri per modello e 100.000 coppie.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Modello | **Straight line** (retta) di base, oppure un modello del catalogo (**Sfoglia…**). I modelli che richiedono un parametro fisso o condiviso non sono proposti. |
| Parametri iniziali | Di base **Valori iniziali del catalogo**, proposti dai dati del primo fit. **Modifica…** apre una tabella con il valore proposto, il tuo valore e i limiti di ogni parametro. Li imposti tutti o nessuno; **Ripristina** torna al catalogo. |
| Perdita | **Cauchy** (predefinita), **Huber** o **Soft L1**. Cauchy dà meno peso di tutte ai punti molto lontani, Huber più di tutte. |
| Metodo di scala | **Fissa** (predefinito) usa la scala dei residui che scrivi tu. **MAD pilota** la stima da un primo fit ordinario. |
| Scala dei residui | La scala usata da **Fissa**, un numero maggiore di 0 (predefinito 1), nelle unità di Y. |
| Valutazioni massime | Da 50 a 100.000 (predefinito 20.000). |
| Soglia di peso basso | Fra 0 e 1 (predefinita 0,25). I punti con peso sotto la soglia vengono cerchiati nel grafico. |
| Confronta con il fit ordinario | Aggiunge il fit ai minimi quadrati delle stesse coppie alle tabelle e, come linea tratteggiata, al grafico. |
| Visualizzazione del grafico | **Curva**, **Residui** o **Pesi**. Si può cambiare dopo con **Impostazioni del grafico…** senza rifare il fit. |

Con **Fissa** scegli una scala vicina alla dispersione normale dei punti attorno alla curva: un residuo alcune volte più grande della scala viene trattato come lontano. Se non conosci la dispersione, usa **MAD pilota**.

## Come si calcola

Per ogni punto il residuo *r* = Y − f(X) viene diviso per la scala *s*, così *u* = *r*/*s*. Il fit minimizza la somma di ρ(*u*²), dove ρ dipende dalla perdita:

* **Cauchy:** ρ(z) = log(1 + z); peso 1/(1 + z).
* **Soft L1:** ρ(z) = 2(√(1 + z) − 1); peso 1/√(1 + z).
* **Huber:** ρ(z) = z se |*u*| ≤ 1, altrimenti 2|*u*| − 1; peso 1 oppure 1/|*u*|.

**MAD pilota** adatta prima il modello con i minimi quadrati ordinari e prende *s* = 1,4826 × la deviazione assoluta mediana di quei residui. Il fattore 1,4826 rende *s* confrontabile con una deviazione standard quando i residui sono normali. Se la MAD è zero, Trama usa il quantile 0,6827 di |*r*| e poi la mediana degli |*r*| non nulli, e nei risultati scrive quale ha usato. Se il fit pilota non riesce, l'analisi si ferma con un errore: non ripiega mai sui minimi quadrati senza dirlo.

## Risultati

1. **Robust parameters**: la stima di ogni parametro, per serie e gruppo.
2. **Robust fit**: una riga per fit con N, numero di parametri, perdita, scala dei residui e come è stata ottenuta, funzione obiettivo, somma dei quadrati dei residui, RSDR, numero di punti a peso basso e stato.
3. **Robust residuals**: una riga per osservazione con la riga d'origine, X, Y osservato e previsto, residuo, residuo standardizzato, **Influence weight** e **Low weight**.
4. **Robust curve**: 201 punti sull'intervallo di X osservato, in scala logaritmica quando il modello lo richiede.
5. **Ordinary comparison** (se richiesto): parametri e somma dei quadrati dei residui dei due fit. Se il fit ordinario non riesce, la tabella lo dice e il risultato robusto resta.

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano, così progetti ed esportazioni non dipendono dalla lingua.

Il grafico cerchia i punti a peso basso senza toglierli. **Residui** mostra il residuo rispetto a X con la linea dello zero; **Pesi** mostra il peso di ogni punto su un asse da 0 a 1, con la linea della soglia.

## Come leggere i pesi

Il peso dice quanto un punto è stato ridimensionato in questo fit. Serve a trovare i punti da ricontrollare; la decisione va presa guardando i dati, non solo il numero. Il peso non è una probabilità e non è il risultato di un test sugli outlier.

Il fit robusto dà solo le stime: niente errori standard, intervalli di confidenza, p o AICc. RSDR descrive la dispersione dei residui. Per gli intervalli e il confronto fra modelli usa **Regressione non lineare** o **Adatta un'equazione personalizzata**.

Un punto con X estremo può comunque tirare la curva, perché i pesi si calcolano sui residui verticali.

## Errori

Un valore sbagliato lascia aperto il dialogo e indica il campo, fino al singolo valore iniziale. Se il problema compare solo durante il fit (mancata convergenza, parametri che i dati non riescono a separare), il dialogo si riapre con i tuoi valori e un messaggio; il risultato precedente resta finché un nuovo fit non riesce.
