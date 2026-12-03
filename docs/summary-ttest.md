# Test t non appaiato da riepiloghi

[Indice delle guide](indice.md) · [English](summary-ttest.en.md)

Usa **Confronto tra gruppi → Test t non appaiato da riepiloghi** quando devi confrontare due gruppi indipendenti ma hai solo media, dispersione e numerosità di ciascuno, per esempio presi da un articolo. Se hai i singoli valori, usa il test t normale: permette anche di controllare la distribuzione dei dati.

## Dati

Due modi, scelti in **Dati in ingresso**:

* **Gruppi nelle righe**: una riga per gruppo, con colonne per **Gruppo** (facoltativa), **Media**, **Dispersione** e **Numerosità campionaria**.
* **Sottocolonne di riepilogo**: colonne con nomi del tipo `A [Mean]`, `A [SD]`, `A [N]`, una terna per gruppo, da scegliere in **Variabili**; **Riga dei riepiloghi** dice quale riga leggere.

**Tipo di dispersione** dice cosa contiene la colonna: **Deviazione standard**, **Errore standard** (della media) o **CV (%)**. Trama la converte in DS: DS = ES × √N, oppure DS = |media| × CV / 100 (con media zero il CV non si può convertire). Controlla bene questa scelta: scambiare DS ed ES cambia molto il risultato.

Servono esattamente due gruppi completi, ognuno con N intero di almeno 2, e almeno una DS positiva. Le righe con una cella vuota o esclusa vengono saltate ed elencate nel foglio **Omitted groups**.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Disegno | **Welch** (predefinito): varianze separate, gradi di libertà di Welch–Satterthwaite. **Student**: varianza comune, N₁ + N₂ − 2 gradi di libertà. |
| Differenza ipotizzata | La differenza sotto l'ipotesi nulla, di base 0. |
| Livello di confidenza (%) | Predefinito 95. Cambia l'intervallo, non il p. |

Il test è bilaterale. La differenza è sempre **primo gruppo meno secondo**, nell'ordine in cui compaiono nel foglio.

**Welch o Student?** Welch va bene sia con varianze uguali sia con varianze diverse e costa pochissimo quando sono uguali: è la scelta più sicura. Student è giusto solo se le due varianze sono davvero simili.

## Esempio

Pressione sistolica in due gruppi di un articolo: placebo media 142,0, DS 12,0, N 24; farmaco media 134,5, DS 15,0, N 20.

| Disegno | Differenza | ES | gdl | t | p | IC 95% |
|---|---:|---:|---:|---:|---:|---|
| Welch | 7,5 | 4,153 | 36,17 | 1,806 | 0,079 | da −0,92 a 15,92 |
| Student | 7,5 | 4,069 | 42 | 1,843 | 0,072 | da −0,71 a 15,71 |

Il farmaco abbassa la media di 7,5 mmHg, ma l'intervallo comprende lo zero: con questi numeri la differenza non è dimostrata. Inserendo gli errori standard (2,449 e 3,354) con **Errore standard** si ottiene lo stesso risultato.

## Risultati

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano.

* **t-test**: i due gruppi con le loro righe d'origine, differenza, ES, intervallo, differenza ipotizzata, t, gdl, p e una nota se qualcosa non è rappresentabile.
* **Summaries used**: media, DS e N davvero usati, dopo la conversione.
* **Omitted groups**: le righe saltate e il motivo.
* **Settings**: le scelte fatte.

Il grafico mostra la differenza delle medie con il suo intervallo.

## Come leggere il risultato

* Il test presuppone gruppi indipendenti e medie circa normali. Dai riepiloghi non si può controllare la distribuzione, la presenza di valori anomali o se le misure sono appaiate: va verificato nella fonte dei dati.
* Per gruppi appaiati (le stesse persone prima e dopo) questo test non va bene: servono le differenze individuali.
* L'intervallo stima la differenza fra le medie, non dove cadrà una nuova osservazione.
