# Regressione di Theil–Sen

**Analizza → Regressione di Theil–Sen…** (inglese: *Analyze → Theil–Sen regression…*; nell'elenco è in *Regressione e curve*, subito dopo Huber) stima una retta robusta su coppie X, Y. La pendenza è la mediana delle pendenze di tutte le coppie con X diverse. Un valore anomalo di Y sposta poco la retta.

È disponibile nell'interfaccia Classica Qt. La ricetta si salva nel progetto (`.alab`). Copia e CSV conservano le cifre memorizzate. Esempio: `docs/examples/Regressione-Theil-Sen.alab`.

## Ricetta

Due colonne numeriche distinte, un identificativo di riga facoltativo, il metodo dell'intercetta e il livello dell'intervallo in percentuale. I valori proposti sono intercetta **separata** e **95%**. In italiano il livello accetta la virgola. La casella **Grafico collegato** parte accesa.

Il dialogo conta le coppie utilizzabili e le righe omesse. Servono almeno tre coppie finite e almeno due X distinte. Se una colonna della ricetta non è più nel foglio, il messaggio chiede di sceglierla di nuovo per ripristinare il legame.

## Stima

Ogni coppia non ordinata con X diverse contribuisce una pendenza, anche se la pendenza è nulla o ripetuta. Con un numero pari di pendenze la mediana è il punto medio dei due valori centrali.

- Intercetta **separata**: mediana(Y) − pendenza × mediana(X).
- Intercetta **congiunta**: mediana(Y − pendenza × X).

L'intervallo riguarda solo la pendenza. È bilaterale e approssimato, con la correzione di Sen per i pari di X e di Y. Le metà si arrotondano al pari. Se Y è costante la retta è orizzontale e l'intervallo è [0, 0]. Se la varianza è negativa o gli indici non sono definiti, la stima resta e i limiti risultano non stimabili, con la causa nelle note.

## Risultati

Tre fogli: **Stima** (pendenza, intercetta, limiti, metodo, livello), **Conteggi** (n, omesse, coppie totali, coppie con X uguale, pendenze usate) e **Diagnostica** (ID, riga originale, osservato, stimato, residuo Y − Ŷ, esito). Le righe omesse restano in diagnostica. Nessuna riga viene cancellata da sola.

Il grafico mostra i punti ammessi e la retta tra il minimo e il massimo di X, con il metodo dell'intercetta. Non c'è una banda di previsione.

Il calcolo si ferma prima di allocare più di 2.000.000 di pendenze valide. Annulla non lascia un risultato parziale. Un cambio dell'intercetta, un ritocco estetico o la riapertura di una figura già pronta riusano le pendenze quando i dati non sono cambiati.
