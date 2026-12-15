# Permutazione appaiata dei ranghi

Analizza → Confronto tra gruppi → Friedman. Il test globale di Friedman non cambia. Quando una famiglia di confronti è attiva, **Metodo dei confronti** sceglie come si provano le coppie. **Dunn** mantiene i confronti approssimati di Dunn già presenti. **Permutazione appaiata dei ranghi** sostituisce quel foglio per la famiglia richiesta.

La famiglia resta Tutte le coppie, Contro un controllo o Coppie selezionate. Contro un controllo mette il controllo nella prima colonna. Le coppie selezionate tengono l’ordine scritto nella finestra.

## Che cosa viene messo in rango

Ogni soggetto è messo in rango su **tutti i livelli dell’analisi**, con ranghi medi nei pareggi. Una coppia non rimette in rango da sola le sue due colonne. Aggiungere o togliere un livello cambia i ranghi delle coppie che restano.

Per una coppia ordinata A, B il punteggio di un soggetto è d = 2 × (rango di A − rango di B), tenuto come intero. Un pareggio fra quei due livelli contribuisce zero. La tabella mostra la media di (rango di A − rango di B), cioè la somma di d divisa per 2N, con il segno. N è il numero di soggetti completi. Blocchi non nulli conta i soggetti con d ≠ 0.

## L’ipotesi nulla

Entro ciascun soggetto i due livelli della coppia sono scambiabili. Gli altri livelli restano al loro posto. Il test cambia di segno i punteggi non nulli in modo indipendente e conta le assegnazioni la cui somma assoluta è almeno la somma assoluta osservata. Il valore p è quel conteggio diviso per 2^m, dove m è il numero di soggetti informativi. Se m è 0 la coda è 1/1 e p è 1, anche se era stato chiesto Monte Carlo.

**Calcolo del valore p**

- **Esatto** enumera ogni assegnazione dei segni. Si ferma a 18 soggetti informativi in una coppia (262.144 assegnazioni). Tutta la famiglia è controllata prima di contare qualsiasi coppia. Oltre il limite la finestra nomina la coppia su questo campo.
- **Monte Carlo** riporta (estremi + 1) / (B + 1). Il default è 9.999 repliche e seme 0. La stessa ricetta e lo stesso seme si ripetono. I punteggi con lo stesso valore assoluto sono estratti insieme da una binomiale con probabilità 1/2, così il lavoro non cresce come repliche × soggetti.
- **Automatico** usa la coda esatta fino a 18 soggetti informativi e Monte Carlo dopo. Una coppia di soli pareggi resta esatta con p = 1.

La colonna Metodo di ogni riga è il calcolo usato per quella riga: Esatto o Monte Carlo. Le note riportano le repliche e il seme quando è stato usato Monte Carlo.

## Holm e W di Kendall

Holm aggiusta i valori p grezzi della sola famiglia richiesta, compresa una coppia con tutti i punteggi a zero. Per questo metodo è fisso. La decisione usa il p aggiustato a piena precisione e p ≤ alfa. Alfa è l’alfa di Dunn della finestra.

La W di Kendall è W = Q / [N (k − 1)], con Q la statistica di Friedman corretta per i pareggi e N i soggetti completi. È una tabella in più di questo metodo. La tabella globale di Friedman non viene riscritta.

Una ricetta senza Metodo dei confronti resta su Dunn, con le stesse tabelle di prima.
