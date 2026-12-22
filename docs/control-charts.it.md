# Carte di controllo di Shewhart

Scegli **Analisi → Carte di controllo…** (nella finestra delle analisi è sotto **Esplorazione e sintesi dei dati**, dopo gli intervalli di tolleranza) per seguire una misura nel tempo rispetto a limiti stimati su un periodo di riferimento. Ci sono due carte:

- **I–MR**: un punto per riga, il valore individuale e il range mobile di due valori consecutivi;
- **X̄–R**: un punto per sottogruppo di n righe (da 2 a 10), la media del sottogruppo e il suo range.

L’analisi scrive sei fogli (Statistiche, Limiti, Segnali, Righe omesse, Punti, Impostazioni) e aggiunge due grafici collegati, valori e dispersione, con lo stesso asse della sequenza. Il foglio di lavoro viene solo letto: l’analisi non modifica celle, non riempie lacune e non sposta valori.

I limiti di controllo descrivono come variava il processo di riferimento. Non sono limiti di specifica, e l’analisi non ha campi per quelli.

## Un esempio

`docs/examples/Carte-di-controllo.alab` contiene i due fogli qui sotto (sorgente `tests/data/control_chart/dati/`), le due analisi con le loro carte e due layout con la carta dei valori sopra quella della dispersione.

Il foglio `individuali` ha 19 righe: I01–I08 sono il riferimento (`base`), I09–I19 il monitoraggio. I11 è vuota. Con **Carta** = I–MR, **Misura** = `Valore`, **Colonna della fase** = `Fase`, riferimento `base`, monitoraggio `monitoraggio` e la regola degli otto punti attiva:

| Carta | Centro | LIC | LSC |
|---|---|---|---|
| Valori individuali | 10 | 6.96048632218845 | 13.03951367781155 |
| Range mobile | 1.1428571428571428 | 0 | 3.7337142857142855 |

La media del riferimento è 10 e la media dei suoi sette range mobili è 8/7; σ̂ = MR̄/1,128 = 1.0131712259371835. I10 = 14 è oltre il LSC. I11 è una lacuna: la linea si interrompe, il range mobile di I12 resta vuoto perché scavalcherebbe la lacuna, e il foglio Righe omesse riporta «Valore: vuota». Da I12 a I19 i valori salgono piano sopra la linea centrale: con la regola attiva, I19 è l’ottavo punto consecutivo dallo stesso lato e viene segnalato.

Il foglio `sottogruppi` ha sette lotti di tre righe (A–D riferimento, E–G monitoraggio). Con **Carta** = X̄–R, **Sottogruppo** = `Lotto` e n = 3:

| Carta | Centro | LIC | LSC |
|---|---|---|---|
| Medie dei sottogruppi | 10.083333333333334 | 8.037333333333333 | 12.129333333333333 |
| Range dei sottogruppi | 2 | 0 | 5.148 |

Il lotto E (media 15) è oltre il LSC delle medie, il lotto G (range 15) oltre il LSC dei range. Il lotto F ha un valore vuoto: compare tra gli omessi con n atteso 3 e n valido 2, e resta nella sequenza come lacuna in posizione 6.

Gli stessi numeri sono in `tests/data/control_chart/atteso.json`; `oracolo.py` li ricalcola dai CSV e `verifica.py` confronta con essi un JSON esportato.

## Dati

Pagina **Dati**:

| Campo | Significato |
|---|---|
| Carta | I–MR oppure X̄–R. |
| Misura | La colonna numerica. |
| Colonna della fase | La colonna che dice quali righe sono riferimento e quali monitoraggio. |
| Fase di riferimento, Fase di monitoraggio | Due livelli diversi della colonna della fase. Le righe con un altro livello, o senza fase, tra la prima e l’ultima riga delle due fasi sono lacune; le righe fuori da quel tratto vengono escluse. |
| Ordine | **Ordine del foglio** (dall’alto in basso) oppure una colonna numerica o di date, in ordine crescente. A parità vale l’ordine del foglio. Una riga senza valore d’ordine viene esclusa ed elencata. |
| Identificativo di riga (facoltativo) | Una colonna che dà il nome a ogni punto (I–MR) nelle tabelle, nelle carte e nel riquadro di selezione. Senza, il punto prende il numero di riga del foglio. |
| Sottogruppo, Numerosità del sottogruppo n | Solo X̄–R. Le righe di un sottogruppo devono essere contigue nell’ordine scelto e in una sola fase; un sottogruppo spezzato in due tratti, o presente in entrambe le fasi, viene rifiutato indicando le righe. |

Ogni riga di riferimento deve precedere tutte le righe di monitoraggio nell’ordine scelto. Se una riga di riferimento viene dopo una di monitoraggio, la finestra rifiuta la ricetta e indica le due righe.

Un valore vuoto, escluso, di testo o non finito è una lacuna. Mantiene la sua posizione nella sequenza; la linea si interrompe e nulla viene interpolato. Nella I–MR anche il range mobile si interrompe alla lacuna e al cambio di fase, quindi il primo punto valido dopo un’interruzione non ha range mobile. Nella X̄–R un sottogruppo è completo solo con esattamente n righe con valore valido. I sottogruppi incompleti restano nella sequenza come lacune e vengono elencati con posizione, n atteso e n valido; un sottogruppo con più di n righe viene rifiutato.

## Limiti

I limiti vengono solo dalla fase di riferimento, a tre sigma, con le costanti tabulate:

- I–MR: X̄ ± 3·MR̄/d2 con d2 = 1,128; limiti del range mobile D3·MR̄ e D4·MR̄ con D3 = 0, D4 = 3,267.
- X̄–R: X̿ ± A2·R̄; limiti del range D3·R̄ e D4·R̄, con A2, D3 e D4 per la n scelta (per n ≥ 7, D3 > 0 e la carta dei range ha un limite inferiore positivo).

Medie, range e limiti si calcolano in aritmetica razionale esatta sui valori memorizzati e sulle costanti come sono stampate (1,128, non il suo vicino binario), con un solo arrotondamento finale: coincidono fino all’ultima cifra con l’oracolo del pacchetto. Il LIC dei valori può essere negativo: non viene tagliato a zero. La I–MR richiede almeno due range mobili validi nel riferimento, la X̄–R almeno due sottogruppi di riferimento completi: altrimenti la finestra spiega cosa manca prima di eseguire. Quando il riferimento non ha variabilità (tutti i valori uguali) i limiti coincidono con il centro, la colonna Nota del foglio Limiti lo dice e sopra i risultati compare un avviso.

## Segnali

Un punto è un segnale quando sta strettamente oltre un limite; un punto esattamente sul limite non lo è. La regola facoltativa nella pagina **Opzioni** (spenta in partenza) segnala l’ottavo punto consecutivo dallo stesso lato della linea centrale; il conteggio riparte da un punto uguale al centro, da una lacuna e dal cambio di fase. I segnali sono scritti a parole nei fogli Punti e Segnali e disegnati con forme che non dipendono dal colore: un quadrato vuoto oltre un limite, un triangolo per la regola degli otto punti, una croce in fondo all’asse per una lacuna. I segnali non cambiano mai i dati.

## Risultati e carte

- **Statistiche**: punti, punti di riferimento e di monitoraggio, lacune, stime del riferimento (media, media dei range mobili o dei range, σ̂), punti con segnale e righe omesse.
- **Limiti**: centro, LIC e LSC delle due carte con costanti e formula.
- **Segnali**: una riga per segnale con posizione, punto, righe del foglio, carta, valore, limite e regola.
- **Righe omesse**: righe e sottogruppi esclusi o mostrati come lacune, con il motivo.
- **Punti**: l’intera sequenza, con valori, limiti, segnali e stato di ogni punto. Le due carte leggono questo foglio.
- **Impostazioni**: la ricetta, la regola d’ordine, gli intervalli di riferimento e di monitoraggio e i riferimenti bibliografici.

Tutti i numeri sono mostrati e copiati con tutte le cifre memorizzate.

Fai clic su un punto di una delle due carte per selezionarlo: un anello lo evidenzia e il riquadro sopra indica posizione, punto, righe del foglio e stato. Con un doppio clic, o con **Mostra righe sorgenti**, selezioni le sue righe nel foglio. Le righe vengono ritrovate per identità, quindi anche dopo un riordino del foglio il punto apre le sue righe. Nei risultati, un doppio clic su una riga di Punti, Segnali o Righe omesse fa lo stesso.

Le due carte sono grafici normali: stile, esportazione (PNG, SVG, PDF, TIFF) e layout funzionano come per gli altri grafici e non ricalcolano l’analisi. L’anello di selezione non viene mai esportato. Le due carte hanno gli stessi margini fissi, quindi in un layout una sopra l’altra i loro assi della sequenza coincidono punto per punto.

Modificare un valore del monitoraggio aggiorna il suo punto e lascia i limiti identici fino all’ultima cifra; modificare un valore del riferimento ricalcola i limiti una volta. Annulla e Ripeti fanno lo stesso. Un progetto `.alab` conserva carta, colonna e livelli della fase, ordine, identificativo, sottogruppo, n e regola.

Su 50.000 righe il calcolo richiede circa 0,15 s; ogni carta si disegna in circa 0,3 s, e una modifica con il suo ricalcolo richiede circa mezzo secondo nella finestra.

## Non incluso

Carte per attributi (p, np, c, u), EWMA, CUSUM, limiti di specifica e indici di capacità (sono nella [capacità di processo](process-capability.it.md)), regole di Western Electric diverse dall’ottavo punto facoltativo e limiti da uno standard (σ nota).

## Riferimenti

NIST/SEMATECH e-Handbook of Statistical Methods, §6.3.2.1–6.3.2.2. Montgomery D. C., *Introduction to Statistical Quality Control*, 8ª ed., Wiley 2019, cap. 6.
