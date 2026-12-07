# Anderson–Darling per più campioni

**Analizza → Confronto tra gruppi → Anderson–Darling per più campioni.** Confronta da due a sedici campioni indipendenti. Il test di normalità di Anderson–Darling su un solo campione è un comando diverso e non cambia.

La statistica è A² di Scholz–Stephens non standardizzata (equazione 7), con i midrank. Una trasformazione strettamente monotona, e il riordino delle righe o dei gruppi, lasciano A² invariata. I valori duplicati sono osservazioni distinte. Se tutti i valori finiti sono uguali, A² e p restano vuoti e le assegnazioni sono 0.

## Code esatta e Monte Carlo

La coda esatta conta le permutazioni delle etichette, con le numerosità fisse, per cui A²* ≥ A², pareggi compresi. Il confronto in virgola mobile usa la tolleranza 1e-8 × max(1, |A²|) e coincide con l’enumerazione razionale sui casi piccoli del pacchetto. Automatico enumera finché le assegnazioni sono al più 200.000 e le visite alle osservazioni restano entro 50.000.000; altrimenti estrae un campione Monte Carlo. Non passa all’approssimazione normale. Esatto, oltre uno dei due limiti, conserva A² e lascia p vuoto.

Monte Carlo mescola un vettore di etichette con le numerosità fisse, così ogni allocazione è equiprobabile. Riporta (eccedenze + 1) / (B + 1), l’errore standard di quella stima e l’intervallo di Clopper–Pearson al 99% sul conteggio delle eccedenze su B. Il seme è memorizzato. L’estrazione è rifiutata se B × N supera 50.000.000. Lo stesso tetto di visite copre il test globale, le repliche e le coppie scelte, ed è controllato prima di costruire una permutazione. Annullare scarta il risultato parziale.

## Coppie e grafico

I confronti a coppie sono disattivati. Ogni coppia scelta usa lo stesso metodo richiesto e lo stesso numero di repliche, con un seme ricavato dal seme principale e dalle due etichette: la coppia è la stessa in entrambi gli ordini e non dipende dalle altre. A² e p globali non cambiano quando si aggiungono le coppie. Holm si applica solo alle coppie il cui p è stimabile. Una coppia costante, o una coppia oltre il tetto, tiene p vuoto e resta fuori dalla famiglia.

La ECDF è disattivata. Proporzione o percentuale cambiano solo la figura. La tabella dei punti resta in [0, 1]. La banda simultanea facoltativa usa l’epsilon di Dvoretzky–Kiefer–Wolfowitz. Il livello di confidenza, da 90 a 99,9, si salva solo se la banda è attiva. Il seme, il numero di repliche e le coppie scelte restano nella ricetta quando quei controlli sono nascosti.

Ogni campione richiede almeno due valori finiti. Le celle mancanti ed escluse sono contate per gruppo.

Il progetto di esempio è [examples/Anderson-Darling.alab](examples/Anderson-Darling.alab). Le schermate fuori schermo sono in [examples/anderson-darling-campioni](examples/anderson-darling-campioni).
