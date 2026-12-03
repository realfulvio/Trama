# Intervalli di tolleranza

[Indice delle guide](indice.md) · [English](tolerance-intervals-093.md)

Usa **Esplorazione e sintesi dei dati → Intervalli di tolleranza** per trovare l'intervallo che dovrebbe contenere una certa quota di **tutti i singoli valori** di una popolazione, per esempio "il 90% dei pezzi di un lotto", con una confidenza dichiarata. Risponde a una domanda diversa da quella di un intervallo di confidenza:

| | Descrive | Con più dati |
|---|---|---|
| Intervallo di confidenza della media | dove probabilmente sta la **media** | si stringe verso un punto |
| Intervallo di tolleranza | dove probabilmente stanno i **singoli valori** | si assesta vicino alla dispersione vera della popolazione |

## Due percentuali

* **Copertura della popolazione (%)**: la quota di tutti i valori che l'intervallo dovrebbe contenere. Predefinita 90.
* **Livello di confidenza (%)**: quanto vuoi essere sicuro che contenga davvero almeno quella quota. Predefinito 95. A lungo andare, circa il 95% degli intervalli costruiti così contiene almeno la copertura dichiarata.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Variabili | Da 1 a 24 colonne numeriche, ognuna analizzata per conto suo. |
| Gruppo | Facoltativo. Un intervallo per gruppo e variabile, fino a 48 gruppi. Le righe con il gruppo vuoto restano fuori e vengono contate. |
| Distribuzione | **Normale** (predefinita) o **Senza distribuzione**. |
| Lati | **Bilaterale** (predefinito), **Inferiore** (un limite con sotto solo una piccola quota) o **Superiore**. |
| Copertura della popolazione (%), Livello di confidenza (%) | Come sopra. |
| Mostra grafico | Spento di base. |

**Normale o senza distribuzione?** L'intervallo normale è più stretto ma richiede dati vicini alla normale; controllalo prima (aiuta un grafico Q–Q). Quello senza distribuzione non fa ipotesi sulla forma, ma richiede molti più valori: con pochi dati non arriva alla confidenza chiesta.

## Esempio

`docs/examples/tolerance-intervals.csv` nel pacchetto Windows (dati sintetici): il lotto A ha i valori da 1 a 60, il lotto B da 81 a 92. Variabile **Signal**, Gruppo **Group**, copertura 90%, confidenza 95%:

| Lotto | N | Media | DS | k | Inferiore | Superiore |
|---|---:|---:|---:|---:|---:|---:|
| A | 60 | 30,5 | 17,464 | 1,958 | −3,692 | 64,692 |
| B | 12 | 86,5 | 3,606 | 2,655 | 76,928 | 96,072 |

Con il 95% di confidenza, almeno il 90% del lotto B sta fra 76,9 e 96,1. Il lotto B ha meno valori, quindi il suo fattore k è più grande: meno informazione, margine più largo.

Con **Lati = Superiore** i limiti superiori diventano 58,598 (A, k = 1,609) e 94,469 (B, k = 2,210). Con **Senza distribuzione** e **Inferiore**, il lotto A ha come limite il secondo valore più piccolo, 2 (confidenza raggiunta 98,62%); il lotto B dice **Insufficient sample**: dodici valori danno al massimo il 71,76% di confidenza per questa copertura.

## Come si calcola

Con *n* valori, media *x̄*, deviazione standard *s*, copertura *P* e confidenza *γ*:

* **Normale, bilaterale** (approssimazione di Howe): *k* = z((1 + *P*)/2) · √[(*n* − 1)(1 + 1/*n*) / χ²(1 − *γ*; *n* − 1)], limiti *x̄* ± *k*·*s*.
* **Normale, unilaterale** (esatto): *k* è il quantile *γ* della distribuzione t non centrale con *n* − 1 gradi di libertà e parametro di non centralità z(*P*)·√*n*, diviso per √*n*. Limite *x̄* − *k*·*s* oppure *x̄* + *k*·*s*.
* **Senza distribuzione**: i limiti sono valori ordinati del campione, scelti in modo che la confidenza, calcolata da una distribuzione beta, raggiunga quella chiesta. Trama prende l'intervallo più stretto che ci riesce; la confidenza reale di solito è un po' più alta ed è mostrata come **Achieved confidence (%)**. Quando non bastano nemmeno il valore più piccolo e il più grande, il risultato è **Insufficient sample** e **Maximum confidence (%)** mostra il massimo che il campione può dare.

## Risultati

* **Tolerance intervals**: una riga per variabile e gruppo con N, media, DS, i limiti, il fattore k (normale), i ranghi e le due confidenze (senza distribuzione) e uno stato. Le celle che non si applicano restano vuote.
* **Settings**: metodo, formula, scelte, valori mancanti e interpretazione.

Lo stato può essere **OK**, **Insufficient sample**, **Variance not measurable** (tutti i valori uguali) o **Calculation unavailable**. I nomi dei fogli e degli stati restano in inglese anche con l'interfaccia in italiano.

Il grafico disegna un segmento orizzontale per ogni intervallo bilaterale e un triangolo per un limite unilaterale, un pannello per variabile e una riga per gruppo.

## Come leggere il risultato

* Un intervallo di tolleranza richiede un processo stabile: valori di una sola popolazione, indipendenti fra loro. Mescolare lotti con medie diverse dà un intervallo che non descrive nessuno dei due.
* La confidenza senza distribuzione è esatta per dati continui; con molti valori ripetuti (da arrotondamenti) è approssimata, e **Settings** lo dice.
* Limiti: 100.000 valori per variabile, 24 variabili, 48 gruppi.
