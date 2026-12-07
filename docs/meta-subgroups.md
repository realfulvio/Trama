# Meta-analisi per sottogruppi

La [meta-analisi delle stime](meta-analysis.md) può stimare un effetto separato per ogni sottogruppo di studi (per esempio adulti e bambini, o due famiglie di farmaci) e verificare se i sottogruppi differiscono. È una scheda in più della stessa analisi: senza colonna dei sottogruppi l’analisi resta quella di prima, con gli stessi fogli, lo stesso grafico e gli stessi numeri. English version: [Subgroup meta-analysis](meta-subgroups.en.md).

## Come attivarla

1. **Analizza → Esplorazione e sintesi dei dati → Meta-analisi delle stime**, oppure **Cambia parametri** su un’analisi esistente.
2. Nella scheda **Variabili** scegli come sempre Studio, Stima, Errore standard e Misura.
3. Nella scheda **Sottogruppi** scegli la **Colonna dei sottogruppi**. La scheda mostra subito i livelli trovati nelle righe usabili.
4. Scegli il modello di eterogeneità e, se servono, l’ordine dei livelli, i confronti a coppie e le opzioni del grafico. Premi Esegui analisi.

Con una colonna dei sottogruppi i campi *Modello di sintesi*, *Intervallo (effetti casuali)* e *Omissione di uno studio alla volta* della scheda Opzioni sono disattivati: li sostituisce il modello di eterogeneità. *Misura*, *Livello di confidenza*, *Intervallo di predizione* e *Mostra il grafico* restano validi.

## Dati

Una riga per studio, come nella meta-analisi semplice, più una colonna di categorie. I livelli sono presi alla lettera: `01` e `1` sono due sottogruppi diversi, un numero `2.0` diventa il livello `2`, gli spazi iniziali e finali vengono tolti, maiuscole e minuscole contano. Trama non accorpa mai due livelli.

Una riga con stima, errore standard o sottogruppo vuoti, esclusi o non validi (testo, valore infinito, errore standard ≤ 0, rapporto ≤ 0) non ferma l’analisi: finisce nel foglio *Righe omesse (sottogruppi)* con la riga d’origine e la causa, per esempio `Errore standard: non positivo`. Servono da 2 a 32 sottogruppi e al massimo 100.000 studi.

Con **Rapporto** si inseriscono i rapporti così come sono e come errore standard quello di ln(rapporto). I calcoli sono sulla scala logaritmica; stime e limiti vengono riportati come rapporti, esponenziati una sola volta. L’errore standard dei fogli resta sulla scala del modello (colonna *ES (scala del modello)*).

## Modelli di eterogeneità

Siano *y*ᵢ e *v*ᵢ = ES²ᵢ la stima e la varianza dello studio *i*, *g*(*i*) il suo sottogruppo, *m*_g il numero di studi del sottogruppo *g*, *N* gli studi e *G* i sottogruppi.

| Modello | Pesi | Quando si può usare |
|---|---|---|
| **Effetto comune (tau² = 0)** | 1/*v*ᵢ | sempre |
| **Tau² condivisa (REML)** (predefinito) | 1/(*v*ᵢ + τ²), una sola τ² | se *N* − *G* > 0; un sottogruppo con un solo studio è ammesso |
| **Tau² separata per sottogruppo (REML)** | 1/(*v*ᵢ + τ²_g) | se ogni sottogruppo ha almeno 2 studi |

La tau² condivisa è stimata con REML sul modello con una media per sottogruppo (*G* parametri fissi), usando somme per sottogruppo: il costo cresce con *N*, non con *N*². La radice dell’equazione REML si cerca su una griglia e poi con il metodo di Brent; se non c’è radice positiva τ² = 0 e lo stato è *Al confine (zero)*. Con la tau² separata ogni sottogruppo ha la sua REML.

Quando la tau² separata non è possibile la voce resta visibile ma disattivata, e una nota dice quale sottogruppo ha un solo studio. Lo stesso controllo avviene anche prima del calcolo, così il messaggio nomina il campo e il sottogruppo.

Per ogni sottogruppo:

```text
W_g = Σ wᵢ        μ_g = Σ wᵢ yᵢ / W_g        ES(μ_g) = √(1/W_g)        μ_g ± z·ES(μ_g)
```

## Differenze tra sottogruppi

```text
Q_M = Σ_g W_g (μ_g − μ_w)²     μ_w = Σ W_g μ_g / Σ W_g     gl = G − 1
```

Con l’effetto comune e la tau² condivisa è un test di Wald; con la tau² separata i pesi contengono τ²_g stimate e il test è un’approssimazione *Wald plug-in*, scritta nel foglio.

Il foglio riporta anche **Q_E**, l’eterogeneità residua a pesi fissi 1/*v*ᵢ attorno alle medie a effetto comune dei sottogruppi, con *N* − *G* gradi di libertà. Q_E e Q_M rispondono a domande diverse: Q_E dice se gli studi variano dentro i sottogruppi, Q_M se le medie dei sottogruppi differiscono.

I **confronti a coppie** (facoltativi) danno per ogni coppia μ_g − μ_h con ES = √(1/W_g + 1/W_h), intervallo di Wald, z, p e p corretto con Holm su tutte le coppie. Per i rapporti la stima e i limiti sono rapporti fra sottogruppi.

## Intervallo di predizione

Se chiesto, per ogni sottogruppo con *m*_g ≥ 3 studi:

```text
μ_g ± t(m_g − 2) · √(τ² + ES(μ_g)²)
```

È approssimato. Con meno di 3 studi la colonna *Stato della predizione* lo dice; con l’effetto comune non esiste (non c’è varianza fra studi).

## Ordine dei livelli

L’ordine iniziale è quello di prima comparsa nelle righe usate. Nella scheda Sottogruppi si sposta un livello con **Sposta su**/**Sposta giù** o con Alt+↑/Alt+↓, e **Ripristina** rimette l’ordine di prima comparsa. L’ordine viene salvato con l’analisi e vale per i fogli e per il grafico.

Se i dati cambiano dopo il salvataggio, i livelli salvati ancora presenti mantengono il loro ordine, quelli nuovi vanno in fondo nell’ordine di prima comparsa e quelli spariti vengono tolti. La colonna *Cambi dei livelli* del foglio *Eterogeneità dei sottogruppi* riporta entrambe le cose, per esempio `aggiunti in fondo: Delta`. Lo stesso avviso compare nella scheda prima del calcolo.

## Fogli

1. **Studi per sottogruppo**: sottogruppo, studio, riga di origine, stima, ES, limiti e peso nel sottogruppo (%), con gli studi raggruppati nell’ordine dei livelli.
2. **Righe omesse (sottogruppi)**: riga d’origine, studio, sottogruppo e causa.
3. **Sottogruppi**: studi, stima, ES sulla scala del modello, limiti, tau² e suo stato, Q a tau² = 0 con gl e p, I², limiti e stato della predizione.
4. **Eterogeneità dei sottogruppi**: studi, sottogruppi, righe omesse, misura, scala, modello, inferenza, livello, tau² condivisa, gl residui, cambi di livello.
5. **Differenze tra sottogruppi**: Q_M e Q_E con statistica, gl, p, pesi e tipo di inferenza.
6. **Confronti tra sottogruppi**: solo se richiesti.

Ogni numero mostra tutte le cifre a schermo, nella copia e nel CSV.

## Grafico

Il forest plot ha un’intestazione per sottogruppo con il numero di studi (*Alpha (k = 3)*), gli studi con quadrati proporzionali al peso nel sottogruppo, un rombo per la stima del sottogruppo, l’intervallo di predizione tratteggiato e distinto, e la linea di nessun effetto (0 per le differenze, 1 per i rapporti). Con i rapporti l’asse è logaritmico. La legenda sta sotto l’asse e dice quanti studi sono disegnati su quanti stimati.

*Ordine degli studi nel grafico*, *Studi nel grafico* e *Studi per sottogruppo nel grafico* cambiano solo il disegno: non rifanno il calcolo e non toccano i fogli, come titolo, colori e formato del grafico.

Con molti studi: *Tutti gli studi* disegna fino a 1.000 studi uno per uno. Oltre quel numero l’analisi chiede una scelta esplicita: *Pesi maggiori per sottogruppo* (i più pesanti di ogni sottogruppo, da 1 a 1.000) oppure *Solo le sintesi dei sottogruppi*. Tutti gli studi restano nei fogli. A schermo il grafico si adatta alla finestra: con molte righe conviene ingrandirlo con lo zoom o esportarlo, perché l’esportazione usa l’altezza calcolata sul numero di righe. PNG, SVG e PDF sono vettoriali dove il formato lo permette.

## Esempio

Il progetto [Meta-analisi-sottogruppi.alab](examples/Meta-analisi-sottogruppi.alab) contiene i dati qui sotto e l’analisi già impostata.

| studio | sottogruppo | effetto | se |
|---|---|---|---|
| S1 | Alpha | −1 | 1 |
| S2 | Alpha | 1 | 1 |
| S3 | Alpha | 3 | 1 |
| S4 | Beta | 1 | 1 |
| S5 | Beta | 3 | 1 |
| S6 | Beta | 5 | 1 |

Con la tau² condivisa: τ² = 3, μ_Alpha = 1 e μ_Beta = 3 con ES 1.15470053837925146 ciascuno, Q_M = 1.5 con 1 gl e p = 0.22067136191984324, Q_E = 16 con 4 gl e p = 0.00301916365112261. Il confronto Alpha − Beta vale −2 con ES 1.63299316185545207.

## Verifiche

I cinque casi del pacchetto di accettazione (`tests/data/meta_subgroups/atteso.json`, `verifica.py`) e un confronto indipendente con **metafor** 5.2.1 su R 4.3.3 (`oracolo-metafor.R`, `confronto_metafor.py`) con varianze diverse, un sottogruppo di un solo studio, tau² al confine ed etichette lunghe: scarto massimo 5,7·10⁻¹⁴. Il benchmark `benchmark.py` misura 50.000 studi in 8 sottogruppi.

## Limiti

* Un solo fattore di sottogruppo; niente meta-regressione con più moderatori (per quello c’è la [meta-regressione](meta-regression.md)).
* Le stime si inseriscono con il loro errore standard; non si possono dare limiti di confidenza al posto dell’ES.
* Con la tau² separata Q_M è un’approssimazione (Wald plug-in) e non tiene conto dell’incertezza delle τ²_g.
* L’intervallo di predizione è approssimato e richiede almeno 3 studi nel sottogruppo.
