# Confronti nominali appaiati (Stuart–Maxwell e Bowker)

Il comando è in **Confronto tra gruppi → Confronti nominali appaiati** (in inglese *Paired nominal comparisons*). Si usa quando gli stessi soggetti, o coppie appaiate, sono classificati due volte nello stesso insieme di categorie: prima e dopo, oppure da due valutatori. Il comando riporta due test e non disegna un grafico.

- **Stuart–Maxwell** chiede se le due distribuzioni marginali sono uguali.
- **Bowker** chiede se la tabella è simmetrica, cioè se ogni transizione e il suo inverso sono ugualmente frequenti.

Per un esito binario resta il comando **Proporzioni appaiate**, che offre il test esatto, il mid-p e il chi-quadro con correzione di continuità. Su una 2×2 informativa entrambe le statistiche di questo comando valgono (b − c)² / (b + c): il McNemar asintotico **senza** correzione di continuità. Quel numero è diverso dalla statistica con correzione usata da Proporzioni appaiate.

## Orientamento: Prima → Dopo

Le righe sono Prima e le colonne sono Dopo. Il conteggio n_ij è il numero di coppie che erano la categoria i prima e la categoria j dopo. Il delta nel foglio dei margini è Dopo − Prima (il segno meno è U+2212). Scambiare le due colonne scambia i margini e cambia il segno di ogni delta; le due statistiche restano uguali. L'ordine confermato delle categorie riordina soltanto le tabelle.

## Formati di ingresso

| Campo | Significato |
|---|---|
| Formato di ingresso | **Osservazioni** (predefinito, salvo che il foglio sia già una matrice di conteggi) oppure **Matrice di conteggi**. |
| Prima, Dopo | Solo osservazioni. Due colonne diverse, una coppia per riga. |
| Etichette di riga, Colonne dei conteggi | Solo matrice. La colonna delle etichette e una colonna numerica per categoria. |
| Ordine delle categorie | L'ordine usato in ogni tabella dei risultati. Il dialogo propone l'ordine trovato sul foglio; si conferma o si riordina. |

I campi nascosti non sono controllati e non finiscono nella ricetta. Le ricette conservano i nomi e i valori inglesi dei campi, qualunque sia la lingua dell'interfaccia. Le etichette delle categorie restano come sono state scritte e non si traducono: una categoria di nome Bowker resta Bowker.

### Osservazioni

Una coppia con una cella vuota o esclusa in una delle due colonne è **scartata per intero**. Il numero di coppie scartate è nel foglio Test. L'intero 1 e il testo `"1"` sono categorie diverse. Le etichette si distinguono, per esempio `1 (int)` e `1 (str)`. L'ordine proposto è quello di prima comparsa sulle coppie complete: prima la colonna Prima, poi le etichette nuove della colonna Dopo. Si accettano da 2 a 32 categorie.

### Matrice di conteggi

La matrice deve essere quadrata. Le categorie di riga e di colonna sono lo stesso insieme, allineate per identità anche se l'ordine fisico delle colonne è diverso. Una riga completamente vuota si salta. Una cella esclusa o mancante in una riga usata è rifiutata, come un'etichetta duplicata, insiemi di riga e colonna diversi, un conteggio negativo, frazionario, booleano o non finito, e un totale zero. Più di 32 categorie è rifiutato prima di allocare la tabella. Un conteggio, e il totale, sopra 2^53 è rifiutato.

## Che cosa si calcola

Non c'è un grafico. I quattro fogli sono **Matrice di transizione**, **Margini**, **Test** e **Contributi di Bowker**.

### Stuart–Maxwell

Per ogni categoria, d_i è il conteggio Prima meno il conteggio Dopo. Le categorie unite da una coppia discordante (n_ij + n_ji > 0) formano una componente. I gradi di libertà sono la somma, sulle componenti, di (dimensione − 1). Una categoria che concorda solo con sé stessa resta in tabella e non aggiunge gradi di libertà. La statistica usa il blocco ridotto di ogni componente; se ogni differenza conservata è zero la statistica è esattamente zero e non si risolve alcun sistema. **Non** si usa k − 1 quando la rete delle discordanze è disconnessa. I gradi di libertà nominali restano vuoti, così una tabella disconnessa non viene presentata come se ne avesse k − 1.

### Bowker

Ogni coppia di categorie con i prima di j nell'ordine confermato contribuisce (n_ij − n_ji)² / (n_ij + n_ji) quando il denominatore è positivo. La statistica è quella somma. I gradi di libertà **effettivi** sono il numero di coppie informative, e il valore p usa quelli. I gradi di libertà **nominali** k(k − 1)/2 sono riportati accanto. La nota elenca le coppie con totale positivo sotto 5 (fino a otto, poi `+N`) e il numero di coppie con totale zero. La coda del chi-quadro è approssimata.

### Valori p

Entrambi i valori p sono la coda superiore del chi-quadro, calcolata come nell'oracolo della consegna (funzione di errore complementare e ricorrenza con il log-gamma), senza chiamare SciPy. Con zero gradi di libertà il valore p resta vuoto: lo stato dice **valore p non calcolato**. Una statistica zero con gradi di libertà positivi ha p = 1. Non ci sono test esatto, mid-p né correzione di continuità. Un valore p vuoto è un valore mancante e in JSON diventa `null`; non è mai un NaN mostrato a schermo.

Se non ci sono coppie discordanti entrambe le statistiche sono 0, entrambi i gradi di libertà effettivi sono 0 ed entrambi i valori p sono vuoti. Bowker riporta comunque i gradi di libertà nominali e il numero di coppie a totale zero.

## Limiti

- Da 2 a 32 categorie.
- Fino a 2.000.000 di righe di osservazioni.
- Ogni conteggio, e il totale, al massimo 2^53. Un valore più grande è rifiutato.
- Le etichette e l'ordine confermato restano nella ricetta salvata.

L'esempio [Confronti-nominali-appaiati.alab](examples/Confronti-nominali-appaiati.alab) è il ciclo di cinquanta coppie complete e una coppia scartata, con l'ordine confermato A, B, C.
