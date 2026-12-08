# PERMANOVA

Scegli **Esplorazione e sintesi dei dati → PERMANOVA** (subito dopo la correlazione di distanza) quando vuoi sapere se due o più gruppi differiscono su **più risposte insieme**, senza supporre la normalità multivariata. La PERMANOVA a un fattore (Anderson 2001) scompone i quadrati delle distanze fra le righe in una parte fra gruppi e una dentro i gruppi, come un'ANOVA, e giudica la pseudo-F permutando le etichette dei gruppi.

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## Un esempio

`docs/examples/PERMANOVA.alab` (sorgente `tests/data/permanova/`) contiene il foglio `blocchi` del pacchetto, il foglio sintetico `tre-gruppi` e sette analisi già calcolate.

| Foglio | Distanza | Blocco | N | Pseudo-F | R² | p | Assegnazioni |
|---|---|---|---|---|---|---|---|
| blocchi | Euclidea | Blocco | 6 | 11,222222222222223 | 0,7372262773722629 | 0,25 esatto (2 / 8) | 8 |
| blocchi | Bray–Curtis | Blocco | 6 | 10,21867110050786 | 0,7186797576422506 | 0,25 esatto (2 / 8) | 8 |
| blocchi | Euclidea | nessuno | 6 | 11,222222222222223 | 0,7372262773722629 | 0,1 esatto (2 / 20) | 20 |
| tre-gruppi | Euclidea | Blocco | 12 | 41,04545454545455 | 0,9011976047904192 | 0,0007407407407407407 esatto (6 / 8.100) | 8.100 |
| tre-gruppi | Euclidea standardizzata | nessuno | 12 | 38,26632462488786 | 0,8947770228218016 | 0,00017316017316017316 esatto (6 / 34.650) | 34.650 |
| tre-gruppi | Bray–Curtis | Blocco | 12 | 38,76121038341167 | 0,895980718983177 | 0,0007407407407407407 esatto (6 / 8.100) | 8.100 |
| tre-gruppi | Euclidea | Blocco | 12 | 41,04545454545455 | 0,9011976047904192 | 0,0008 Monte Carlo (B = 9.999, seme 2026) | 8.100 |

In `blocchi` le tre coppie A/B formano solo 8 assegnazioni distinte delle etichette dentro i blocchi, compresa quella osservata: due hanno una pseudo-F almeno uguale all'osservata, quindi p = 2/8. Senza blocco le assegnazioni diventano 20 e p = 2/20. La riga u13 di `tre-gruppi` non ha Sp1: viene omessa ed elencata con il motivo `Sp1: mancante`.

Gli stessi valori escono da R con **vegan** 2.6.4 (`adonis2` con la matrice di tutte le permutazioni non identiche: `oracolo.R` del pacchetto e `oracolo-esteso.R`, risultati in `riferimento-vegan.tsv`), con scarti relativi sotto 4·10⁻¹⁶ su somme dei quadrati, R², pseudo-F e p.

## Pagina Dati

| Campo | Significato |
|---|---|
| Risposte | Almeno due colonne numeriche, spuntate nell'ordine voluto (frecce per riordinare). |
| Fattore | La colonna che definisce i gruppi (testo o numeri); servono almeno 2 livelli e più righe che gruppi. |
| Blocco (facoltativo) | La colonna che definisce le righe **scambiabili**: le etichette del fattore si permutano solo dentro ciascun blocco e la numerosità di ogni gruppo in ogni blocco resta la stessa. Il blocco non entra nel modello come termine. |
| Identificativo di riga (facoltativo) | Una colonna che nomina le righe omesse. |

Si usano solo le righe con un numero finito in ogni risposta e un livello del fattore (e del blocco); le altre (cella vuota, testo, valore non finito, cella esclusa) finiscono nel foglio delle righe omesse con colonna e motivo. Sotto i campi un riquadro dice quante righe complete, gruppi e blocchi ci sono e quante assegnazioni distinte delle etichette esistono, prima di premere OK. Un secondo riquadro ricorda che anche una **differenza di dispersione** fra i gruppi può rendere grande la pseudo-F.

## Pagina Opzioni

| Campo | Scelte |
|---|---|
| Distanza | **Euclidea** sui valori del foglio. **Euclidea (standardizzata)**: ogni risposta centrata e divisa per la sua DS (N − 1) sulle righe usate; una risposta costante è un errore sul campo. **Bray–Curtis**: Σ\|x − y\| / Σ(x + y) sui valori originali, che non devono essere negativi; due righe tutte a 0 non hanno dissimilarità. In entrambi i casi l'errore nomina le righe coinvolte. |
| Valore p | **Automatico** (predefinito): esatto se le assegnazioni distinte rientrano nel limite, altrimenti Monte Carlo, e il risultato lo dice (`Esatto (automatico)` o `Monte Carlo (automatico: troppe assegnazioni per il test esatto)`). **Esatto**: tutte le assegnazioni distinte, compresa l'osservata. **Monte Carlo**: B permutazioni casuali dentro i blocchi. |
| Permutazioni, Seme | Per Automatico e Monte Carlo: B da 99 a 1.000.000 (predefinito 999), seme da 0 a 2⁶⁴ − 1. Lo stesso seme con gli stessi dati ridà lo stesso p. |

Le somme dei quadrati vengono dai quadrati delle distanze: SS totale = Σ_{i<j} d²_ij / N, SS residua = Σ_gruppi Σ_{i<j nel gruppo} d²_ij / n_gruppo, SS gruppi = SS totale − SS residua; pseudo-F = (SS gruppi / (gruppi − 1)) / (SS residua / (N − gruppi)) e R² = SS gruppi / SS totale. Un'assegnazione è *estrema* se la sua pseudo-F è almeno l'osservata, con una tolleranza di 2⁻³⁶ · SS totale per non perdere i pareggi numerici; la coda comprende sempre l'osservata. Esatto: p = estreme / assegnazioni distinte. Monte Carlo: p = (estreme + 1) / (B + 1), con l'errore standard Monte Carlo; ogni permutazione estrae N chiavi casuali da `numpy Generator(PCG64(seme))` e ordina le etichette di ciascun blocco secondo le chiavi.

p resta vuoto, con il motivo nello stato, quando la varianza residua è zero (righe identiche dentro ogni gruppo) o quando le etichette hanno una sola assegnazione distinta, per esempio se ogni blocco contiene un solo gruppo. Se tutte le righe sono identiche anche pseudo-F e R² restano vuoti.

## Limiti e prestazioni

La distanza euclidea non costruisce mai la matrice N × N: le somme vengono dai centroidi dei gruppi. Bray–Curtis tiene una sola matrice N × N dei quadrati delle distanze e la riusa quando cambiano soltanto il seme o le permutazioni. I limiti sono controllati **prima** di iniziare e un calcolo rifiutato non viene mai ridotto a un campione:

| Calcolo | Limite |
|---|---|
| Euclidea, permutazioni | permutazioni · N · risposte ≤ 2·10⁹ (50.000 × 6 con fino a 6.666 permutazioni) |
| Bray–Curtis, matrice | N ≤ 5.000 (200 MB) e N² · risposte ≤ 2,5·10⁹ |
| Bray–Curtis, permutazioni | permutazioni · N² · gruppi ≤ 2,5·10¹⁰ |
| Esatto | al massimo 100.000 assegnazioni distinte e 2·10⁹ operazioni |

Il calcolo si può annullare in qualsiasi momento: non resta nessun risultato parziale. Le misure di tempi e memoria sono nella descrizione della PR e in `tests/bench_permanova.py`.

## Fogli dei risultati

- **PERMANOVA**: fattore, blocco, distanza, N, righe omesse, gruppi, blocchi, pseudo-F, R², p, metodo usato per p, assegnazioni distinte, permutazioni valutate, estreme, errore standard Monte Carlo, seme e stato.
- **PERMANOVA: tabella**: gruppi, residuo e totale con gradi di libertà, somme e medie dei quadrati, R², pseudo-F e p.
- **PERMANOVA: gruppi** (numerosità per gruppo), **PERMANOVA: blocchi** (numerosità per gruppo e assegnazioni distinte di ogni blocco), **PERMANOVA: righe omesse**, **PERMANOVA: impostazioni** (definizioni, scambiabilità, limiti in vigore).

Tutte le cifre sono mostrate; copie ed esportazioni usano i valori completi.

Non fanno parte di questa analisi il test della dispersione (PERMDISP), i confronti a coppie e i disegni con più fattori.

Riferimenti: Anderson M. J. (2001), *Austral Ecology* 26, 32–46; McArdle B. H., Anderson M. J. (2001), *Ecology* 82, 290–297; Oksanen J. et al., pacchetto R vegan, `adonis2`.
