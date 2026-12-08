# Test esatto dei segni

Scegli **Analizza → Test esatto dei segni…** (nella finestra delle analisi sta in **Confronto tra gruppi**, subito dopo Wilcoxon) quando ti basta sapere se i valori stanno più spesso sopra o sotto una soglia, senza ipotesi sulla forma della distribuzione. Funziona su una colonna sola oppure su due colonne appaiate, e il valore p viene dalla binomiale esatta.

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## Un esempio

`docs/examples/Test-esatto-dei-segni.alab` contiene i tre fogli usati qui sotto (sorgente `tests/data/sign_test/dati/`), un foglio `bordi` con una colonna vuota, un infinito e un membro di coppia escluso, e le analisi già impostate.

Il foglio `coppie` ha dieci soggetti misurati prima e dopo un trattamento. La riga 9 non ha il valore *Dopo* e la riga 10 non ha *Prima*: tutte e due vengono scartate e compaiono fra le righe scartate con il motivo.

| ID | Prima | Dopo |
|---|---|---|
| 1 | 11 | 9 |
| 2 | 12 | 12 |
| 3 | 13 | 15 |
| 4 | 14 | 18 |
| 5 | 15 | 20 |
| 6 | 16 | 22 |
| 7 | 17 | 26 |
| 8 | 18 | 28 |
| 9 | 19 | |
| 10 | | 20 |

Con **Colonne appaiate**, Prima = `Prima`, Seconda = `Dopo` e δ = 0, Z = Dopo − Prima vale −2, 0, 2, 4, 5, 6, 9, 10 sulle otto righe complete: 6 positivi, 1 negativo, 1 pari, quindi M = 7.

| Analisi | n | + | − | pari | Mediana | IC 95% | Copertura | p bilaterale | p maggiore | p minore |
|---|---|---|---|---|---|---|---|---|---|---|
| `segni`, un campione, δ = 0 | 10 | 7 | 2 | 1 | 2,5 | [−1; 7] | 0,978515625 | 0,1796875 | 0,08984375 | 0,98046875 |
| `coppie`, δ = 0 | 8 | 6 | 1 | 1 | 4,5 | [−2; 10] | 0,9921875 | 0,125 | 0,0625 | 0,9921875 |
| `coppie`, δ = 2 | 8 | 5 | 2 | 1 | 4,5 | [−2; 10] | 0,9921875 | 0,453125 | 0,2265625 | 0,9375 |
| `coppie`, colonne scambiate | 8 | 1 | 6 | 1 | −4,5 | [−10; 2] | 0,9921875 | 0,125 | 0,9921875 | 0,0625 |
| `piccoli`, un campione su `Piccolo` | 4 | 4 | 0 | 0 | 2,5 | illimitato | 1 | 0,125 | 0,0625 | 1 |
| `piccoli`, un campione su `Pari` (tutti 0) | 4 | 0 | 0 | 4 | 0 | illimitato | 1 | — | — | — |

Gli stessi numeri stanno in `tests/data/sign_test/atteso.json`; `verifica.py` li confronta con un'esportazione JSON e `oracolo.R` li ricalcola con `binom.test` di R. Nell'ultima riga M = 0: non c'è nessun segno da contare, quindi il p non viene riportato e lo stato lo dice.

## Dati

Pagina **Dati**:

| Campo | Significato |
|---|---|
| Struttura dei dati | **Un campione**: Z è il valore della colonna. **Colonne appaiate**: Z = Seconda − Prima sulla stessa riga. |
| Valori | La colonna del caso a un campione. |
| Prima, Seconda | Le due colonne della coppia. La stessa colonna in tutte e due viene rifiutata subito, nel dialogo. |
| Identificativo di riga (facoltativo) | Una colonna con il nome di ogni riga, riportato nelle tabelle di dettaglio e delle righe scartate. Il dialogo propone una prima colonna chiamata `ID` o di testo con valori tutti diversi. |

Una riga entra solo se ha un numero finito (entrambi, per una coppia). Una cella vuota, esclusa, di testo o non finita scarta la riga, e il motivo cita la colonna: per esempio «Dopo: vuota» o «B: esclusa». I valori non vengono mai spostati da una riga all'altra per formare una coppia. Se Seconda − Prima supera l'intervallo della doppia precisione la riga viene scartata come «differenza non rappresentabile (overflow)».

## Test e intervallo

Pagina **Test e intervallo**:

| Campo | Predefinito | Significato |
|---|---|---|
| Soglia δ | 0 | Il valore con cui confrontare Z. Accetta anche la virgola decimale. |
| Alternativa | Bilaterale | Bilaterale, Maggiore (più Z sopra δ) o Minore (più Z sotto δ). |
| Livello dell'intervallo (%) | 95 | Fra 0 e 100 esclusi. |
| Tabella di dettaglio delle righe | spenta | Una riga per ogni riga del foglio, con Z e segno oppure il motivo dello scarto. |

Il test conta i positivi (Z > δ) e i negativi (Z < δ) e mette da parte i pari (Z = δ). Con M = positivi + negativi e B = positivi:

- Maggiore: p = Pr(Bin(M, ½) ≥ B)
- Minore: p = Pr(Bin(M, ½) ≤ B)
- Bilaterale: p = min(1, 2 · min(maggiore, minore))

Niente correzione di continuità e niente approssimazione normale. Per le coppie il segno di Seconda − Prima − δ è esatto anche quando la differenza in virgola mobile viene arrotondata proprio su δ.

Mediana e intervallo usano invece tutti gli n valori completi, pari compresi. L'intervallo è [Z(k); Z(n−k+1)] con il k più grande (al massimo n/2) per cui 2 · Pr(Bin(n, ½) ≤ k − 1) ≤ 1 − livello; la colonna **Copertura binomiale** riporta 1 − 2 · Pr(Bin(n, ½) ≤ k − 1), che può superare il livello chiesto perché la binomiale è discreta. Se nessun k ≥ 1 basta (succede con pochi valori, come nel foglio `piccoli` con n = 4) l'intervallo resta illimitato e lo dice. Con molti valori uguali alla mediana la copertura reale può essere più alta di quella riportata.

## Precisione

Fino a 10.000 segni le code si calcolano con interi esatti; fino a 200.000 con coefficienti binomiali esatti e una serie in virgola fissa a 192 bit, quindi il p riportato è l'arrotondamento corretto del valore esatto. Oltre si usa la binomiale di SciPy (Boost), con errore relativo dell'ordine di 10⁻¹². Il foglio delle impostazioni scrive quale strada è stata usata.

Se il p è più piccolo del più piccolo numero normale in doppia precisione (circa 2,2 · 10⁻³⁰⁸) Trama non scrive p = 0: lo stato lo segnala e **log10 p** riporta comunque il valore. Su 50.000 coppie il calcolo richiede circa 0,15 secondi, con o senza la tabella di dettaglio.

## Risultati

- **Test esatto dei segni**: una riga con struttura, soglia, n, M, positivi, negativi, pari, righe scartate, mediana, intervallo con rango k, livello richiesto e copertura binomiale, alternativa, p, log10 p e stato di p.
- **Test esatto dei segni: righe scartate**: riga di origine, identificativo e motivo (solo se c'è almeno una riga scartata).
- **Test esatto dei segni: righe**: la tabella di dettaglio, se attivata.
- **Test esatto dei segni: impostazioni**: le scelte fatte e la descrizione del metodo.

Le tabelle si esportano in CSV o JSON come le altre. L'analisi si salva nel progetto, si riapre con le stesse scelte e si ricalcola da sola quando cambiano le celle del foglio (con Annulla/Ripeti).
