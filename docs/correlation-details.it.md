# Correlazione in dettaglio

[Indice delle guide](indice.md) · [English](correlation-details.md)

Tre analisi in **Esplorazione e sintesi dei dati** misurano quanto due colonne numeriche variano insieme:

| Analisi | A cosa serve |
|---|---|
| **Correlazione** | Una coppia di colonne: il coefficiente, il suo p e, con **Risultati dettagliati**, un intervallo. |
| **Correla con un controllo** | Una colonna contro un massimo di 24 altre, con una correzione per i molti p. |
| **Confronta correlazioni indipendenti** | La stessa correlazione X–Y in due gruppi separati: è diversa? |

Per una matrice intera di correlazioni usa la matrice di correlazione; per togliere l'effetto di altre variabili, la [correlazione parziale](partial-correlation.md); per soggetti misurati più volte, la [correlazione per misure ripetute](repeated-measures-correlation.md).

## Correlazione

| Campo | A cosa serve |
|---|---|
| X, Y | Due colonne numeriche diverse. Una riga si usa solo se ha un valore in entrambe. |
| Metodo | **Pearson** (relazione lineare), **Spearman** (relazione monotona, sui ranghi) o **Kendall** (tau-b, sulle coppie concordanti e discordanti). |
| Risultati dettagliati | Spento di base: il foglio ha solo N, coefficiente e p. Acceso, aggiunge i campi qui sotto e l'intervallo. |
| Alternativa | **Bilaterale** (predefinita), **Positiva** (ρ > 0) o **Negativa** (ρ < 0). |
| Livello di confidenza (%) | Predefinito 95. L'intervallo è sempre bilaterale, anche con un test unilaterale. |
| Valori p di Spearman | **Automatico**, **Esatto** o **Approssimato**. Solo per Spearman. |
| Risorse per Spearman esatto | **Esteso (17 coppie)** (predefinito per le analisi nuove) o **Standard (9 coppie)**: fino a quante coppie si calcola il p esatto. |

**Automatico** usa il p esatto se le coppie rientrano nel limite e l'approssimazione t oltre, scrivendo il motivo in **Reason**. **Esatto** rifiuta i dati oltre il limite invece di cambiare metodo in silenzio. Approfondimento: [Spearman esatto](spearman-exact-extended.md).

### Esempio

Peso (kg) e pressione sistolica (mmHg) di 12 persone:

| Peso | 52 | 58 | 61 | 64 | 67 | 70 | 73 | 77 | 80 | 86 | 90 | 95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pressione | 118 | 121 | 127 | 124 | 131 | 129 | 138 | 135 | 142 | 140 | 151 | 149 |

Con **Risultati dettagliati**:

| Metodo | Coefficiente | p | IC 95% | Note |
|---|---:|---:|---|---|
| Pearson | 0,9635 | 4,8 · 10⁻⁷ | 0,872 – 0,990 | R² = 0,928 |
| Spearman | 0,9650 | 3,5 · 10⁻⁶ (esatto) | 0,841 – 0,993 | |
| Kendall | 0,8485 | 0,00012 | nessuno | Kendall qui non ha intervallo |

I tre metodi concordano: la pressione cresce con regolarità insieme al peso. Una correlazione così forte non dice niente sulla causa.

### Come si calcola

* **Pearson**: p dalla statistica t con n − 2 gradi di libertà; intervallo con la z di Fisher (ES = 1/√(n − 3)), da 4 coppie in su. R² c'è solo per Pearson.
* **Spearman**: Pearson sui ranghi, con ranghi medi per i pareggi. Il p esatto viene da tutte le permutazioni dell'ordine di Y, pareggi compresi; l'approssimazione è t = ρ √((n − 2) / (1 − ρ²)). L'intervallo di Bonett–Wright richiede almeno 11 coppie; sotto, i limiti restano vuoti.
* **Kendall**: tau-b con il p asintotico. Nessun intervallo.

### Risultati

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano.

* **Correlation**: N, coefficiente e p nelle prime tre righe; con Risultati dettagliati anche i limiti, R², i metodi del p e dell'intervallo e il motivo (**Reason**) di ciò che resta vuoto.
* **Pairs**: riga d'origine, X e Y di ogni coppia completa.
* **Ranks**: solo con Spearman.
* **Settings**: le scelte usate.

Il grafico a dispersione usa i valori originali, non i ranghi, e non disegna una retta di regressione.

## Correla con un controllo

**X** è la colonna comune; **Variabili** elenca da 1 a 24 altre colonne. Metodo **Pearson** o **Spearman**, con le stesse opzioni di alternativa, livello e Spearman viste sopra. In più:

| Campo | A cosa serve |
|---|---|
| Valori mancanti | **Casi completi per coppia**: per ogni variabile, le righe in cui X e quella variabile hanno un valore. **Solo casi completi**: solo le righe in cui X e tutte le variabili scelte hanno un valore. |
| Correzione dei p | **Nessuno**, **Holm** o **Benjamini–Hochberg**. |
| Mostra gli intervalli | Disegna gli intervalli nel grafico (attivo di base). |

Una variabile costante o con meno di tre coppie complete resta in tabella come **Unavailable**, con il motivo; le altre si calcolano comunque. La correzione riguarda solo i p: gli intervalli restano puntuali, uno alla volta.

La tabella ha una riga per variabile, nell'ordine scelto. Il grafico mostra ogni coefficiente su una scala da −1 a 1, con il suo intervallo e la linea dello zero.

## Confronta correlazioni indipendenti

Il foglio è in formato lungo: X, Y e **Gruppo**. Si usano esattamente due gruppi, nell'ordine in cui compaiono; le righe con il gruppo vuoto restano fuori e vengono contate. Ogni gruppo deve avere almeno quattro coppie complete.

Trama calcola la correlazione di Pearson in ciascun gruppo, con il suo intervallo, e le confronta con la z di Fisher: z = artanh(r), ES = √(1/(n₁ − 3) + 1/(n₂ − 3)), Z = (z₁ − z₂) / ES. **Positiva** verifica ρ₁ > ρ₂, **Negativa** ρ₁ < ρ₂. La differenza r₁ − r₂ è descrittiva; l'intervallo del confronto è sulla scala z e non viene riportato su r. Quando uno dei coefficienti vale esattamente ±1 il confronto non si può fare, e il foglio lo dice.

I due gruppi devono essere indipendenti: soggetti diversi in ognuno. Trama non può verificarlo dai dati. Per due correlazioni misurate sugli stessi soggetti questo test non va bene.

## Come leggere il risultato

* Pearson misura una relazione a retta. Una relazione forte ma curva può dare un Pearson basso: guarda il grafico prima di fidarti del numero.
* Spearman e Kendall usano solo l'ordine e risentono meno dei valori anomali.
* Un solo punto estremo può creare o nascondere una correlazione. Controlla il foglio **Pairs** e il grafico.
* Con molte coppie anche una correlazione debole diventa significativa. Conta più la grandezza del coefficiente che il p.
