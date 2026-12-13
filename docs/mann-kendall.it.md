# Tendenza di Mann–Kendall

Analizza → Confronto tra gruppi → Tendenza di Mann–Kendall… verifica se una risposta numerica Y ha una tendenza monotona nel tempo.

Tempo è una colonna numerica facoltativa, diversa da Y. Le coppie complete si ordinano per tempo crescente. Senza la colonna Tempo, il tempo è il numero fisico della riga, così un salto lasciato da un dato mancante o escluso resta un salto nella pendenza. Una riga con una cella vuota, esclusa, non numerica o non finita viene scartata ed elencata con la riga originale e il motivo. Tempi uguali fra le righe che restano vengono rifiutati sul campo Tempo, e il messaggio nomina quelle righe. Servono almeno tre coppie complete. Il foglio non viene modificato.

S è il numero di coppie concordanti meno il numero di coppie discordanti. Le coppie si contano con un merge sort dopo l’ordinamento per tempo, in O(n log n), senza elencarle. I pareggi in Y non sono inversioni. Il τ-b di Kendall è S / √(N(N − T)), con N = n(n − 1) / 2 e T il numero di coppie pari in Y. La varianza di S è [n(n − 1)(2n + 5) − Σ t(t − 1)(2t + 5)] / 18 sulle dimensioni dei gruppi di pareggio di Y. Non c’è un termine per i tempi pari, perché i tempi uguali vengono rifiutati. I conteggi sono interi. Quando tutti gli Y sono uguali, S è 0, τ e p restano vuoti e lo stato dice che i valori sono tutti uguali.

Il metodo del valore p ha tre scelte.

- **Automatico** usa la distribuzione esatta di S quando non ci sono pareggi in Y e n ≤ 50, e l’approssimazione normale negli altri casi. Il risultato dice quale è stato usato.
- **Esatto** usa quella distribuzione nella stessa regione. Con pareggi, o con più di 50 osservazioni, S e τ vengono comunque riportati e p resta vuoto, con il motivo.
- **Normale** usa sempre l’approssimazione normale.

Il p esatto usa la distribuzione intera del numero di inversioni. Entrambe le code includono il valore osservato. Il p bilaterale è il minimo fra 1 e il doppio della coda minore. L’approssimazione normale non ha correzione di continuità. Si possono chiedere la tendenza crescente, quella decrescente e il test bilaterale. L’annullamento interrompe il calcolo e non pubblica nulla.

La pendenza di Sen è facoltativa. È la mediana di (Yj − Yi) / (Xj − Xi) sulle coppie i < j, in unità del Tempo: Y per unità di X, oppure Y per riga se Tempo manca. Il risultato indica l’unità. Si calcolano al massimo 2.000.000 di pendenze. Il conteggio è controllato prima di memorizzare quelle differenze; oltre il limite la pendenza resta vuota e lo stato dice perché. Non si costruisce una matrice quadrata, la pendenza non viene arrotondata e non c’è un intervallo di confidenza.

Un valore p ordinario può non essere valido se la serie è autocorrelata o stagionale. Questo test non corregge l’autocorrelazione né la stagionalità, e non dà un intervallo per la pendenza di Sen. Le correzioni per stagionalità e autocorrelazione sono fuori ambito.

La ricetta resta nel progetto. Un progetto salvato da una versione precedente, senza questa analisi, si riapre. Un progetto che contiene l’analisi si riapre con le stesse opzioni, compreso il metodo del valore p e un’esclusione di cella.

## Esempio

`docs/examples/Mann-Kendall.alab` contiene la serie consegnata. La riga 6 di Valore è esclusa e la riga 7 è vuota. Il progetto ha l’analisi esatta e quella normale, entrambe bilaterali e con la pendenza di Sen.
