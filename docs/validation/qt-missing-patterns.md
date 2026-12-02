# Profilo dei dati mancanti in Classica Qt

Il collaudo ha aperto `docs/examples/Profilo-dati-mancanti.alab` sulla revisione `3156c05`. Sulle otto righe dell’esempio, il motore ha restituito sei pattern. I conteggi per X, Y e Z sono rispettivamente 4, 3 e 3. Le frequenze di tutti i pattern e le nove celle della matrice di co-assenza coincidono con l’oracolo del pacchetto.

Dal grafico, il comando **Dettaglio pattern** ha aperto una finestra in sola lettura. Il controllo ha selezionato tre pattern e letto gli identificativi direttamente dalla tabella.

| Pattern (X, Y, Z) | Significato | Righe sorgenti |
| --- | --- | --- |
| 100 | Manca solo X | S03, S04 |
| 000 | Tutti i valori presenti | S01, S08 |
| 111 | Mancano tutti e tre i valori | S05 |

La prova è stata eseguita dal sorgente sul desktop della VM Windows 11, in italiano con tema chiaro e in inglese con tema scuro, a entrambe le scale native. La finestra del dettaglio è rientrata nell’area disponibile in tutte e quattro le combinazioni. Windows ha riportato 96 e 144 DPI per la finestra principale e il dettaglio. A ogni scala sono passati i 19 test su motore, dialogo e filtri di riga. Gli stessi 19 test sono passati su Linux con Qt offscreen.

[Grafico a 144 DPI](../media/missing-patterns-graph-it-144dpi.png) · [Dettaglio delle righe S03 e S04 a 144 DPI](../media/missing-patterns-detail-it-144dpi.png)
