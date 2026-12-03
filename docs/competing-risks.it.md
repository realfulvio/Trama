# Rischi competitivi

[Indice delle guide](indice.md) · [English](competing-risks.md)

Usa **Analisi di sopravvivenza → Rischi competitivi** quando un soggetto può finire in più modi e uno di questi impedisce gli altri. Un paziente morto per un'altra causa non può più avere una recidiva; un dispositivo restituito non può più guastarsi in servizio. La domanda è: **quanto è probabile che la causa *k* sia avvenuta entro il tempo *t*, con le altre cause anch'esse in gioco?**

La risposta è l'**incidenza cumulativa** di ogni causa (stimatore di Aalen–Johansen), con un **test di Gray** facoltativo per confrontare i gruppi. Per stimare l'effetto di covariate sull'incidenza di una causa usa la [regressione di Fine–Gray](fine-gray.it.md).

## Perché non 1 − Kaplan–Meier

Kaplan–Meier tratta un evento competitivo come una censura, come se il soggetto potesse ancora andare incontro alla causa *k*. Quando l'evento competitivo è reale questo è falso, e 1 − KM **sovrastima** la probabilità della causa *k*; con più cause, le curve 1 − KM possono sommare a più di 1. Le incidenze cumulative di tutte le cause più la probabilità di essere liberi da eventi sommano sempre a 1.

Otto soggetti (stato 0 = censurato, 1 e 2 = due cause):

| Tempo | 3 | 1 | 5 | 1 | 0 | 1 | 2 | 4 |
|---|---|---|---|---|---|---|---|---|
| Stato | 2 | 1 | 1 | 0 | 0 | 2 | 1 | 0 |

| Tempo | A rischio | 1 − KM per la causa 1 | Incidenza cumulativa della causa 1 |
|---|---:|---:|---:|
| 1 | 7 | 0,1429 | 0,1429 |
| 2 | 4 | 0,3571 | 0,3214 |
| da 3 a 4 | 3, 2 | 0,3571 | 0,3214 |
| 5 | 1 | 1,0000 | 0,6786 |

Al tempo 5 l'ultimo soggetto ha la causa 1, quindi 1 − KM salta a 1, come se nessuno fosse finito con la causa 2. L'incidenza cumulativa si ferma a 0,6786 perché lo 0,3214 dei soggetti è finito con la causa 2.

## Dati e opzioni

Una riga per soggetto. Nella pagina **Dati**:

| Campo | A cosa serve |
|---|---|
| Tempo | Tempo all'evento o alla censura, 0 o più. |
| Stato | Come è finito ogni soggetto. Codici interi o di testo, un solo tipo per colonna. |
| Gruppo | Facoltativo, fino a 12 gruppi. Senza gruppo la serie unica si chiama *All*. |
| Codice di censura | Lo stato di un soggetto senza evento (predefinito `0`). |
| Codici dell'evento | Un codice per riga, da 1 a 6 cause, nell'ordine delle tabelle. Una causa che non si presenta mai ha una curva a zero. |

Nella pagina **Stime**:

| Campo | A cosa serve |
|---|---|
| Tempi richiesti | Facoltativi, fino a 200: tempi a cui riportare anche le stime. La virgola decimale va bene. |
| Livello di confidenza (%) | Predefinito 95. Intervallo puntuale, limitato a [0, 1]. |
| Test di Gray | **Disattivati**, **Globale (omnibus)** (tutti i gruppi insieme, per ogni causa) o **Globale e a coppie** (anche ogni coppia di gruppi, con la correzione di Holm dentro ogni causa). |

Nella pagina **Grafico**: **Grafico** (**Causa scelta**, indicata in **Causa nel grafico**, oppure **Tutte le cause**), **Visualizzazione** (**Frazione** o **Percentuale**, solo nel grafico) e **Mostra le bande di confidenza**.

Una riga si usa solo se ha tutti i valori scelti; le celle escluse contano come mancanti.

## Come si calcola

A ogni tempo *t*, con Y(t) a rischio, d_k(t) eventi della causa *k* e d(t) eventi di qualunque causa:

```text
F_k(t) = F_k(t−) + S(t−) · d_k(t) / Y(t)
S(t)   = S(t−) · (1 − d(t) / Y(t))
```

Una censura in *t* conta ancora fra i soggetti a rischio in *t*. La varianza è quella di Aalen con il metodo delta e la correzione per i pareggi usata dal pacchetto R `cmprsk`. Il **test di Gray** confronta le funzioni di rischio di sottodistribuzione dei gruppi con un chi quadrato a *G* − 1 gradi di libertà. Quando non si può calcolare (un solo gruppo, una causa senza eventi, un gruppo senza la causa) la cella dice **Unavailable** con il motivo. I risultati sono stati confrontati con `cmprsk` su migliaia di insiemi di dati casuali.

## Risultati

I nomi dei fogli restano in inglese anche con l'interfaccia in italiano.

1. **Cumulative incidence**: per ogni gruppo, tempo e causa: a rischio, eventi, censure, probabilità libera da eventi, CIF, varianza e intervallo.
2. **Time estimates** (con **Tempi richiesti**): le stime ai tempi chiesti; **Beyond follow-up** dopo l'ultimo follow-up di un gruppo.
3. **Gray tests** e **Gray pairwise** (se richiesti): chi quadrato, gdl, p e, per le coppie, il p corretto con Holm.
4. **Settings**: righe usate e omesse, gruppi, cause e metodi.

Il grafico disegna le curve a gradini dell'incidenza cumulativa: una linea per gruppo, oppure con **Tutte le cause** il colore per il gruppo e il tratteggio per la causa. Oltre 12 linee si divide in un pannello per causa.

## Come leggere il risultato

* L'incidenza cumulativa di una causa dipende anche dalle altre: un trattamento che riduce le morti per altre cause può aumentare l'incidenza delle recidive semplicemente perché più pazienti vivono abbastanza da averne una.
* Il test di Gray confronta incidenze cumulative, non rischi specifici per causa. Le due cose possono portare a conclusioni diverse; scrivi quale riporti.
* Gli intervalli sono puntuali, un tempo alla volta.
* Limiti: 100.000 righe, 12 gruppi, 6 cause, 200 tempi richiesti. Un calcolo di Gray lungo si può annullare; il risultato precedente resta.

## Bibliografia

Aalen OO, Johansen S. An empirical transition matrix for non-homogeneous Markov chains based on censored observations. *Scand J Stat* 1978;5:141–150.

Gray RJ. A class of K-sample tests for comparing the cumulative incidence of a competing risk. *Ann Stat* 1988;16:1141–1154. [doi:10.1214/aos/1176350951](https://doi.org/10.1214/aos/1176350951)
