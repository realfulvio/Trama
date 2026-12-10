# PERMANOVA fattoriale

Scegli **Analisi → PERMANOVA fattoriale…** (nella finestra delle analisi si trova in **Esplorazione e sintesi dei dati**, subito dopo coordinate principali e PERMDISP). Estende la [PERMANOVA a un fattore](permanova.it.md) a due fattori fissi incrociati: più risposte numeriche vengono analizzate insieme attraverso le distanze euclidee, come un modello lineare multivariato, e ogni effetto si giudica con una pseudo-F e con permutazioni dei residui.

La PERMANOVA a un fattore resta dov'era e dà gli stessi risultati di prima. Il foglio viene solo letto.

## Un esempio

`docs/examples/PERMANOVA-fattoriale.alab` contiene il foglio `fattoriale` del pacchetto (sorgente `tests/data/permanova_factorial/dati/`), il foglio sintetico `campi` (`tests/data/permanova_factorial/esempio-campi.csv`) e quattro analisi già calcolate.

| Foglio | Modello | Confronto | Gdl | SS termine | Pseudo-F | R² | p |
|---|---|---|---|---|---|---|---|
| fattoriale | A + B + A×B | omnibus (contro 1) | 3, 5 | 134,27777777777797 | 10,409130060292862 | 0,8619828815977189 | 0,004629629629629629 esatto (1 / 216) |
| fattoriale | A + B + A×B | A×B (contro A + B) | 1, 5 | 18,681818181818194 | 4,344608879492601 | 0,11992607962650767 | 0,10185185185185185 esatto (22 / 216) |
| fattoriale | A + B | omnibus (contro 1) | 2, 6 | 115,5959595959598 | 8,630467571644058 | 0,7420568019712113 | 0,023148148148148147 esatto (5 / 216) |
| fattoriale | A + B | A (contro B) | 1, 6 | 112,81818181818187 | 16,846153846153854 | 0,7242251329269878 | 0,032407407407407406 esatto (7 / 216) |
| fattoriale | A + B | B (contro A) | 1, 6 | 4,0181818181818185 | 0,6000000000000001 | 0,025794319802879006 | 0,5509259259259259 esatto (119 / 216) |
| campi | A + B + A×B, standardizzata | omnibus | 5, 37 | 112,64085838643288 | 62,394903517834265 | 0,8939750665589912 | 0,0001 Monte Carlo (automatico, B = 9.999, seme 2026) |
| campi | A + B + A×B, standardizzata | A×B | 2, 37 | 3,242284720358798 | 4,489979151483941 | 0,025732418415546018 | 0,0003 Monte Carlo (automatico) |
| campi | A + B, standardizzata | Concimazione (contro Irrigazione) | 2, 39 | 71,08786314309285 | 83,49965258451984 | 0,5641893900245464 | 0,0001 Monte Carlo (B = 9.999, seme 2026) |
| campi | A + B, standardizzata | Irrigazione (contro Concimazione) | 1, 39 | 28,322085378114426 | 66,53412228136284 | 0,22477845538186053 | 0,0001 Monte Carlo |

In `fattoriale` i tre blocchi hanno tre righe ciascuno, quindi le righe si possono scambiare in 3!·3!·3! = 216 modi dentro i blocchi; vengono valutati tutti, identità compresa. In `campi` le quattro parcelle hanno 10 o 11 righe complete e le permutazioni dentro i blocchi superano di molto il limite dell'esatto, quindi Automatico passa al Monte Carlo e lo scrive nel metodo per p. La riga c07 non ha Fosforo: resta fuori da tutti i modelli ed è elencata con il motivo `Fosforo: mancante`.

R con **vegan** 2.6.4 dà le stesse somme dei quadrati, pseudo-F e R² (`adonis2` con `by = NULL`, `"margin"` e `"terms"`; script `tests/data/permanova_factorial/oracolo-vegan-esteso.R`, risultati in `riferimento-vegan.tsv`), con scarti relativi sotto 2·10⁻¹⁴. Le code delle permutazioni coincidono per i test omnibus; per i singoli termini vegan permuta in un altro modo (vedi *Permutazioni* più sotto), quindi i suoi conteggi sono diversi per costruzione.

## Pagina Dati

| Campo | Significato |
|---|---|
| Risposte | Almeno due colonne numeriche, spuntate nell'ordine voluto. |
| Fattore A, Fattore B | Due colonne diverse (testo o numeri) con almeno due livelli ciascuna. I livelli conservano tipo ed etichetta. |
| Blocco di permutazione (facoltativo) | Le righe si scambiano solo dentro ogni blocco. Il blocco non è un termine del modello. |
| Identificativo di riga (facoltativo) | Una colonna che dà il nome alle righe omesse. |

Per tutti i modelli si usa una sola maschera: una riga entra solo con un numero finito in ogni risposta e un livello di entrambi i fattori (e del blocco). Le altre vanno nel foglio delle omissioni con colonna e motivo. Sotto i campi la finestra mostra, prima di calcolare qualsiasi cosa, le righe complete, il numero di righe di ogni cella A × B, i blocchi con le permutazioni che consentono e il limite dell'esatto.

## Pagina Modello e test

| Campo | Scelte |
|---|---|
| Modello | **Con interazione: A + B + A×B** (predefinito) oppure **Additivo: A + B**, entrambi con intercetta. |
| Distanza | **Euclidea** sui valori del foglio, oppure **Euclidea (standardizzata)**: ogni risposta centrata e divisa per la sua DS (divisore N − 1) sulle righe usate. Una risposta costante su quelle righe viene rifiutata solo con la distanza standardizzata, dove non si può scalare. |
| Valore p | **Automatico**: esatto se le permutazioni dentro i blocchi stanno in 100.000, altrimenti Monte Carlo. **Esatto**: tutte le permutazioni, l'identità una volta. **Monte Carlo**: B permutazioni casuali. |
| Permutazioni, Seme | Solo per Monte Carlo e Automatico: B da 99 a 1.000.000 (predefinito 999), seme da 0 a 2⁶⁴ − 1. |

Che cosa si verifica:

- **Modello additivo**: il test omnibus (A + B contro la sola intercetta), **A aggiustato per B** (A + B contro B) e **B aggiustato per A** (A + B contro A).
- **Modello con interazione**: il test omnibus e **A×B** (A + B + A×B contro A + B). Gli effetti principali in un modello con interazione non si verificano: il loro significato dipende dalla codifica quando c'è l'interazione, quindi per loro non viene dato nessun p.

Per ogni confronto, con Q la base ortonormale di un disegno: SS termine = ‖(Q_pieno Q_pienoᵀ − Q_ridotto Q_ridottoᵀ) Y‖², SS residua = ‖(I − Q_pieno Q_pienoᵀ) Y‖², SS totale = ‖Y − Ȳ‖². I gradi di libertà sono i ranghi dei disegni (così una cella vuota o due fattori confusi si vedono invece di restare nascosti). Pseudo-F = (SS termine / Gdl termine) / (SS residua / Gdl residui). **R² = SS termine / SS totale**: la quota della somma dei quadrati totale, non un R² parziale; le somme dei quadrati aggiustate non devono per forza sommare al totale.

## Permutazioni

Il test usa le permutazioni dei residui di **Freedman–Lane**: si stima il modello ridotto, se ne permutano i residui, li si riaggiunge ai suoi valori stimati e sul risultato si stimano di nuovo il modello pieno e quello ridotto. Le matrici del disegno non si spostano mai. Non è la permutazione delle etichette della PERMANOVA a un fattore e, con un disegno sbilanciato, dà conteggi diversi da quella.

Con un blocco i residui si scambiano solo fra righe dello stesso blocco. Esatto: ogni combinazione delle permutazioni di ciascun blocco, costruita come un unico prodotto ed enumerata una volta, identità compresa. Monte Carlo: `numpy Generator(PCG64(seme))`, un generatore nuovo per ogni confronto, p = (estreme + 1) / (B + 1) con il suo errore standard Monte Carlo; seme, B e numero di permutazioni estreme sono scritti nel risultato. Una permutazione è estrema quando pseudo-F ≥ osservata − 10⁻¹⁰ · max(1, osservata), così i pareggi numerici vengono tenuti.

I p si basano sulla scambiabilità dei residui del modello ridotto anche quando si enumerano tutte le permutazioni: sono approssimati ed esatti solo in casi particolari. Quando i blocchi non consentono nessuno scambio (per esempio una riga per blocco) p resta vuoto e lo stato spiega perché; lo stesso succede quando il modello pieno riproduce esattamente ogni riga.

Una pseudo-F grande può dipendere anche da gruppi dispersi in modo diverso invece che posizionati in modo diverso. La finestra lo ricorda: le [coordinate principali e la PERMDISP](pcoa-permdisp.it.md) controllano le dispersioni.

## Disegni non stimabili

Il disegno viene controllato prima di qualsiasi permutazione:

- **Fattori confusi**: le celle con dati si dividono in gruppi separati, quindi l'effetto di A non si distingue da quello di B (per esempio ogni livello di B compare con un solo livello di A). Il rango è più basso di quello che serve al modello; l'errore è sul Fattore B e nomina le due colonne.
- **Celle vuote** con il modello con interazione: le combinazioni senza righe complete vengono elencate e il modello con interazione viene rifiutato; il modello additivo può comunque funzionare.
- **Nessun residuo**: tante righe quanto il rango del modello pieno (per esempio una riga per cella con l'interazione).
- **Nessuna variazione**: tutte le righe uguali in tutte le risposte.

Il foglio `rango-ridotto` del pacchetto viene rifiutato sul Fattore B per rango insufficiente.

## Limiti e prestazioni

Tutto si ricava dalla matrice N × risposte e dalle fattorizzazioni QR dei disegni: nessuna matrice N × N. I limiti si controllano prima di partire e un calcolo rifiutato non viene mai sottocampionato:

| Grandezza | Limite |
|---|---|
| Righe | 5.000.000 |
| Colonne del disegno del modello più grande | 1.000 |
| Lavoro QR, N · colonne² sui confronti | 10¹⁰ |
| Lavoro delle permutazioni, permutazioni · N · rango · risposte sui confronti | 2·10¹⁰ |
| Test esatto | 100.000 permutazioni dentro i blocchi |

Su 50.000 righe × 6 risposte, 4 × 3 livelli e 99 permutazioni il modello con interazione richiede circa 1,5 s e quello additivo circa 2 s, con un picco sotto 70 MiB (`tests/bench_permanova_factorial.py`). Annulla ferma il lavoro in una frazione di secondo e non tiene risultati parziali.

## Fogli dei risultati

- **PERMANOVA fattoriale: test del modello**: il test omnibus.
- **PERMANOVA fattoriale: test dei termini**: A e B (modello additivo) oppure A×B (modello con interazione).

Entrambi riportano modello pieno e ridotto, N, Gdl termine, Gdl residui, SS termine, SS residua, SS totale, pseudo-F, R² (SS termine / SS totale), p, metodo per p, permutazioni, permutazioni estreme, ES Monte Carlo, seme e stato.

- **PERMANOVA fattoriale: disegno**: righe di ogni cella A × B e, per ogni blocco, le sue righe e le permutazioni che consente.
- **PERMANOVA fattoriale: omissioni** (solo se qualche riga è rimasta fuori): riga di origine, identificativo e motivo.
- **PERMANOVA fattoriale: impostazioni**: definizioni, codifica, confronti, scambiabilità, validità e limiti in vigore.

Tutte le cifre sono visibili; copie ed esportazioni usano i valori completi.

Non fanno parte di questa analisi: fattori casuali o annidati, più di due fattori, covariate, confronti a coppie, distanze non euclidee.

Bibliografia: Anderson M. J. (2001), *Austral Ecology* 26, 32–46; Anderson M. J. (2001), *Can. J. Fish. Aquat. Sci.* 58, 626–639; Freedman D., Lane D. (1983), *J. Bus. Econ. Stat.* 1, 292–298; Oksanen J. et al., pacchetto R vegan, `adonis2`.
