# ANOVA multifattoriale

[Indice delle guide](indice.md) · [English](qt-anova-095.en.md)

Usa **Confronto tra gruppi → ANOVA multifattoriale** quando una risposta numerica dipende da uno o più fattori a categorie (trattamento, tempo, sesso, lotto…) e vuoi sapere quali fattori, e quali loro combinazioni, spiegano le differenze. Con un solo fattore è l'ANOVA a una via; con due o più puoi stimare anche le **interazioni**, cioè se l'effetto di un fattore cambia secondo il livello di un altro.

## Dati

Formato lungo: una riga per osservazione, una colonna con la risposta e una colonna per ogni fattore.

| Risposta | Trattamento | Tempo |
|---:|---|---|
| 9 | Controllo | Inizio |
| 13 | Controllo | Fine |
| 15 | Farmaco | Inizio |
| … | … | … |

Si usano da 1 a 8 fattori, ognuno con 2–128 livelli nelle righe usate. Le righe con una cella vuota o esclusa nella risposta o in un fattore restano fuori. I nomi di colonne e livelli sono presi alla lettera: spazi, `:` e `$` vanno bene.

Se i dati sono in una tabella **Raggruppata** (righe e colonne di gruppi con le repliche), usa **ANOVA a due fattori da dati raggruppati**, che legge quel formato direttamente; per passare al formato lungo vedi [Da lungo a largo e viceversa](reshape-long-wide.md).

## Il modello: quali termini

**Selezione dei termini** decide cosa entra nel modello.

* **Gerarchia completa** (predefinita): tutti gli effetti principali e tutte le interazioni fino all'**Ordine delle interazioni**. Con ordine 1 (il valore di partenza) ci sono solo gli effetti principali; con 2 si aggiungono le interazioni a due fattori, e così via.
* **Termini scelti**: spunti tu i termini, divisi in **Effetti principali**, **Interazioni a due fattori** e **Interazioni a tre fattori**. Si parte dal modello completo e si toglie quello che non serve. Le interazioni arrivano fino all'ordine 3.

Un'interazione richiede sempre i suoi termini di ordine inferiore (gerarchia forte): `Trattamento:Tempo` vuole anche `Trattamento` e `Tempo`. Se ne manca uno il dialogo lo segnala e **Aggiungi i termini richiesti** li rimette. Se togli un fattore dall'elenco, i termini che lo usano restano da parte e tornano quando lo rispunti; **Rimuovi i termini non disponibili** li elimina davvero.

## Somme dei quadrati

Quando i gruppi hanno numerosità diverse (disegno sbilanciato), la quota di variabilità attribuita a ogni termine dipende da come la si calcola. **Somme dei quadrati** offre tre scelte:

| Tipo | Ogni termine è verificato… | Quando usarlo |
|---|---|---|
| **Tipo III** (predefinito) | dopo tutti gli altri termini | La scelta abituale; non dipende dall'ordine dei fattori. |
| **Tipo I** | dopo i termini che lo precedono, nell'**Ordine dei fattori** | Quando c'è un ordine naturale (un fattore di disturbo prima di quello di interesse). |
| **Tipo II** | dopo i termini che non lo contengono | Modelli senza interazioni importanti. |

Con il tipo I compare **Ordine dei fattori**: selezioni un fattore e lo sposti con **Su** e **Giù** (anche Ctrl+Su e Ctrl+Giù), e sotto si legge l'ordine in cui entrano i termini. Con un disegno bilanciato i tre tipi danno lo stesso risultato. Approfondimento: [ANOVA: somme dei quadrati di tipo I, II e III](anova-ss-types.md).

## Esempio

Undici misure di una risposta con due trattamenti e due tempi, disegno sbilanciato (2, 3, 2 e 4 repliche):

| | Inizio | Fine |
|---|---|---|
| Controllo | 9, 11, 12 | 13, 15 |
| Farmaco | 15, 17 | 23, 25, 22, 26 |

Con **Gerarchia completa**, **Ordine delle interazioni** 2 e **Tipo III**:

| Termine | SS | gdl | F | p |
|---|---:|---:|---:|---:|
| Trattamento | 148,491 | 1 | 55,684 | 0,00014 |
| Tempo | 81,123 | 1 | 30,421 | 0,00089 |
| Trattamento:Tempo | 13,754 | 1 | 5,158 | 0,057 |
| Residuo | 18,667 | 7 | | |

Trattamento e tempo contano entrambi; l'interazione (il farmaco sembra crescere di più fra inizio e fine) non raggiunge 0,05 con così pochi dati. Con il **Tipo I** la SS di Trattamento è 237,576 se Trattamento entra per primo e 153,712 se entra dopo Tempo: con un disegno sbilanciato l'ordine conta. La SS dell'interazione e quella residua non cambiano.

## Risultati

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano.

* **ANOVA (type III)** (oppure *type I* / *type II*): per ogni termine SS, gdl, MS, F, p, eta² ed eta² parziale, più la riga residua.
* **Model terms**: con **Termini scelti**, l'elenco dei termini con ordine e gradi di libertà.
* **Multiple comparisons**: compare se scegli un fattore in **Confronta medie marginali per** (o dei fattori in **Fattori dei confronti tra celle**). Per ogni coppia di livelli dà differenza, ES, t, p grezzo, p corretto e intervallo, con la **Correzione** scelta (Holm di base; anche Tukey, Dunnett con i **Livelli di controllo**, Šídák, Bonferroni e altre). Nell'esempio, Controllo − Farmaco = −7,667 (IC da −10,10 a −5,24).

Le altre opzioni del dialogo aggiungono fogli propri:

* [Medie marginali stimate](anova-marginal-means.md), le medie di ogni livello corrette per lo sbilanciamento;
* [Contrasti pianificati](anova-planned-contrasts.md);
* [Diagnostica dei residui](anova-diagnostics-070.md);
* covariate numeriche nel modello: [Covariate nell'ANOVA multifattoriale](covariate-anova.md) e [ANCOVA estesa](ancova-estesa.md);
* il grafico delle medie di cella: [Grafico delle interazioni](interaction-plot.md).

## Come leggere il risultato

* Se un'interazione è importante, gli effetti principali dei fattori coinvolti vanno letti con cautela: l'effetto medio di un fattore può nascondere effetti opposti a livelli diversi dell'altro. Guarda il grafico delle interazioni.
* Il modello presuppone osservazioni indipendenti, residui circa normali e la stessa varianza in tutte le celle. Se le stesse unità sono misurate più volte usa l'[ANOVA a misure ripetute](rm-anova-sphericity.it.md).
* Un p piccolo dice che le medie non sono tutte uguali, non quanto sono diverse: riporta anche le medie e i loro intervalli.
* Celle vuote (una combinazione di livelli senza dati) possono rendere il modello non identificabile; Trama lo dice e indica il campo da cambiare.
