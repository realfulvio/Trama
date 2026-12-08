# Analisi fattoriale esplorativa

Scegli **Esplorazione e sintesi dei dati → Analisi fattoriale esplorativa** (subito dopo l'analisi delle componenti principali) quando più variabili numeriche dovrebbero dipendere da pochi fattori latenti comuni e vuoi stimare quanto ogni variabile dipende da ciascun fattore. La stima è di massima verosimiglianza sulla matrice di correlazione, come `factanal` di R; la rotazione è Varimax, Promax o nessuna. Un'analisi parallela facoltativa confronta gli autovalori con quelli di dati casuali, per aiutare a scegliere il numero di fattori. A differenza della [PCA](pca-reports.md), il modello separa per ogni variabile una parte comune (comunalità) e una parte propria (unicità).

Il foglio viene solo letto: l'analisi non cambia nessuna cella.

## Un esempio

`esempio-iniziale.alab` (sorgente `tests/data/factor_analysis/`; nel portabile `docs/examples/analisi-fattoriale.alab` contiene già le analisi) ha tre fogli:

- `due-fattori`: 240 righe, sei variabili costruite con due fattori.
- `un-fattore`: 125 righe, cinque variabili con un fattore; le righe r002 e r124 non hanno X1 e vengono omesse.
- `singolare`: la colonna `Copia` ripete X1, quindi la matrice di correlazione è singolare e l'analisi viene rifiutata prima di qualsiasi stima.

Con `due-fattori`, 2 fattori e Varimax:

| Variabile | Fattore 1 | Fattore 2 | Unicità |
|---|---|---|---|
| X1 | 0,9374974953115431 | 0,00847632682523708 | 0,12102659841208481 |
| X2 | 0,8075702516137955 | 0,006730014821745666 | 0,34778499329738766 |
| X3 | −0,8124017476610244 | 0,06994867342041759 | 0,335110582298377 |
| X4 | −0,03190547991248306 | 0,8102643205174542 | 0,3424537705957981 |
| X5 | 0,12719511420464555 | −0,7846227256137188 | 0,36818858092048934 |
| X6 | 0,05350582090504191 | 0,5974717024101279 | 0,6401646854100257 |

Test di adeguatezza: χ² = 0,4531355525928126 con 4 gradi di libertà, p = 0,9778999320172015. KMO complessivo 0,7096938543110494; Bartlett χ² = 624,1795612346021 con 15 gradi di libertà.

Con `un-fattore` e 1 fattore: 123 righe usate, 2 omesse, χ² = 2,5305513488662275 con 5 gradi di libertà, p = 0,7718871125509307.

Gli stessi valori escono da R con `factanal(..., rotation = "varimax")` (`oracolo.R` nella stessa cartella). Le unicità coincidono con R entro 4·10⁻⁷; i carichi rientrano nelle tolleranze del pacchetto (5·10⁻⁶ assoluta, 5·10⁻⁵ relativa) dopo il riordino e i segni descritti sotto.

### Fattori correlati: Promax e analisi parallela

`docs/examples/Analisi-fattoriale-Promax.alab` (dati in `tests/data/factor_promax/fattori-correlati.csv`) ha 96 righe e sei variabili costruite con due fattori correlati. Alla riga F023 manca X4 e viene omessa: le righe usate sono 95. L'analisi salvata chiede 2 fattori, Promax con potenza 4, i punteggi, lo scree plot e un'analisi parallela con 499 simulazioni, 95° percentile, seme 144056.

Pattern (i carichi) e correlazioni fra fattori:

| Variabile | Fattore 1 | Fattore 2 | Unicità |
|---|---|---|---|
| X1 | 0,9443731956386907 | −0,03900040431164396 | 0,14990707813292434 |
| X2 | 0,8552876161894354 | −0,016595429896715426 | 0,28488258006210526 |
| X3 | −0,8370165631865311 | −0,04704071510766031 | 0,2509341896566089 |
| X4 | −0,04157803996102246 | 1,0213528324492427 | 0,005 |
| X5 | 0,04940421886740131 | 0,8433872073981382 | 0,23730714509584153 |
| X6 | −0,03420447565937286 | −0,6816794450465447 | 0,5067510642372383 |

Φ₁₂ = 0,5873980728600461. X4 è al limite inferiore 0,005 (caso di Heywood; anche `factanal` di R si ferma lì), ed è per questo che il suo carico di pattern supera 1: in una soluzione obliqua il carico di pattern è un peso di regressione, non una correlazione. Le correlazioni stanno nella matrice di struttura, per X4 0,5583626455298122 e 0,9969299719028402. χ² = 7,099308663633488 con 4 gradi di libertà, p = 0,13073236344187322.

L'analisi parallela trova un solo autovalore sopra la soglia: il secondo autovalore osservato, 1,1416898564864137, resta sotto il 95° percentile di quelli simulati, 1,2762268099207734. Il foglio di sintesi lo riporta (fattori raccomandati 1, identificati fino a 3, fattori nel modello 2), ma il modello tiene i 2 fattori richiesti: la raccomandazione è un'informazione, non cambia la ricetta.

`riferimento.R` nella stessa cartella esegue `factanal` e `promax` con potenze da 2 a 6, e `tests/factor_promax_check.py` fa il confronto: l'adattamento è entro 3·10⁻⁷ da R, e Promax applicata agli stessi carichi Varimax coincide con `promax` di R a circa 10⁻¹⁵.

## Dati

Una riga per osservazione, una colonna per variabile. Nella pagina **Variabili**:

| Campo | Significato |
|---|---|
| Variabili | Almeno 4 colonne numeriche. Il dialogo propone tutte le colonne numeriche del foglio. |
| Identificativo di riga (facoltativo) | Una colonna con un nome per ogni riga, riportato nei fogli dei punteggi e delle righe omesse. Il dialogo propone una prima colonna di testo con valori tutti diversi. |

Una riga entra nel calcolo solo se ha un numero finito in **tutte** le variabili scelte. Una cella vuota, esclusa, di testo o non finita omette l'intera riga, che compare nel foglio **righe omesse** con la riga di origine, l'identità della riga (`base:N`, la stessa usata dagli altri fogli collegati), l'identificativo e il motivo (per esempio «X1 mancante»). Se escludi tutta la riga, anche l'identificativo è escluso: la riga resta riconoscibile dalla riga di origine e dall'identità.

Il dialogo rifiuta, prima della stima:

- meno di 4 variabili, o righe complete non più numerose delle variabili;
- una colonna costante;
- una matrice di correlazione singolare: il messaggio indica il rango e, quando c'è, la coppia di colonne perfettamente correlate;
- un numero di fattori per cui i gradi di libertà ((p − k)² − p − k) / 2 sono negativi. Una nota sotto il campo dice quanti fattori al massimo consentono le variabili scelte.

Con gradi di libertà uguali a 0 il modello è stimato e pubblicato, ma il test χ² non esiste: p resta vuoto e una nota lo spiega.

## Pagina Modello

| Campo | Significato |
|---|---|
| Numero di fattori | k ≥ 1, entro il limite di identificazione indicato dalla nota. |
| Rotazione | **Varimax** (predefinita), **Promax** o **Nessuna**. Con un solo fattore non c'è nulla da ruotare. |
| Potenza Promax | Visibile solo con Promax. Un intero da 2 a 6, predefinito 4 come in `promax` di R. |
| Tolleranza Varimax | Visibile con Varimax e Promax (Promax parte da Varimax). Predefinita 1e-05, come `varimax` di R; ammessi valori in (0; 0,01]. |
| Pubblica i punteggi fattoriali | Aggiunge il foglio dei punteggi, una riga per osservazione usata. |
| Mostra lo scree plot | Crea il grafico collegato degli autovalori. |

## Pagina Analisi parallela

| Campo | Significato |
|---|---|
| Esegui l'analisi parallela | Spenta di norma. Da spenta i campi sotto sono nascosti, non si simula nulla e la ricetta conserva i valori digitati. |
| Simulazioni | B, da 99 a 4.999, predefinito 499. |
| Percentile | Da 90 a 99, predefinito 95. |
| Seme | Un intero da 0 a 2⁶⁴ − 1, predefinito 0. Lo stesso seme dà le stesse soglie. |

Prima di simulare il dialogo controlla il lavoro N · p · (p + 4) · B. Oltre 10¹¹ rifiuta e dice quante simulazioni al massimo consentono i dati, oppure che le righe sono troppe anche per 99 simulazioni.

## Calcolo

**Stima.** Trama minimizza la discrepanza di massima verosimiglianza di `factanal` sulle unicità Ψ, con L-BFGS-B e limiti 0,005 ≤ ψ ≤ 1. I carichi non ruotati vengono dagli autovettori di Ψ^−½ R Ψ^−½. La ricerca parte da cinque punti fissi (il punto iniziale di R, (1 − k/2p)/diag(R⁻¹), poi 0,3, 0,6, 0,9 e metà del punto di R) e tiene il migliore: con gli stessi dati il risultato è sempre identico. Non si usano pseudoinverse né perturbazioni dei dati.

Gli esiti sono distinti nello stato del foglio **adattamento del modello**:

- **OK**;
- **Unicità al limite inferiore**: almeno una ψ vale 0,005 (caso di Heywood); la colonna «Al limite inferiore» del foglio carichi dice quale;
- **Matrice di correlazione mal condizionata**: numero di condizione oltre 10⁸; il risultato c'è, ma va letto con cautela;
- nessuna partenza converge: l'analisi non pubblica nulla e il messaggio lo dice.

**Test.** χ² = (n − 1 − (2p + 5)/6 − 2k/3) · discrepanza minima, con ((p − k)² − p − k) / 2 gradi di libertà, la stessa correzione di Bartlett di `factanal`.

**Varimax.** Rotazione ortogonale con normalizzazione di Kaiser. Con la tolleranza predefinita le iterazioni si fermano quando il criterio cresce meno di 1e-05 in termini relativi, esattamente come `varimax` di R: è la scelta che rende i numeri confrontabili con R. Quella regola si ferma un po' prima del massimo del criterio: in `due-fattori` i carichi a convergenza piena differiscono fino a 0,006 (44 iterazioni con 1e-05, 157 con 1e-10). Se ti serve il massimo, scegli una tolleranza più piccola, per esempio 1e-10.

**Promax.** Esattamente `promax` di R: Varimax con normalizzazione di Kaiser (stessa tolleranza), poi il bersaglio Q = V·|V|^(m − 1) elemento per elemento, l'adattamento ai minimi quadrati U = (VᵀV)⁻¹VᵀQ con una decomposizione QR, colonne riscalate con √diag((UᵀU)⁻¹), pattern Λ = V U. Le correlazioni fra fattori sono Φ = (T⁻¹)(T⁻¹)ᵀ, con T la rotazione completa dai carichi non ruotati; la struttura è Λ Φ. Prima di pubblicarla Φ viene controllata (simmetrica, diagonale unitaria, semidefinita positiva entro 10⁻⁸) e pubblicata con la diagonale esattamente 1. Se V ha rango minore di k (valori singolari sotto 10⁻⁷ volte il massimo, la tolleranza di `lm.fit` di R) o UᵀU è singolare, l'analisi viene rifiutata con un messaggio invece di pubblicare una rotazione che R non darebbe. Con un fattore non si ruota nulla e Φ = 1.

**Ordine e segni.** I fattori sono ordinati per somma dei quadrati dei carichi decrescente (a parità, conta l'ordine delle colonne); in ogni fattore il carico di valore assoluto massimo è positivo. Con Promax ordine e segni sono quelli della soluzione Varimax da cui parte, così i fattori restano riconoscibili quando cambi rotazione. Punteggi e matrice di rotazione seguono lo stesso ordine e gli stessi segni.

**Punteggi.** Metodo di regressione di Thomson: punteggi = Z · R⁻¹ Λ per fattori ortogonali, Z · R⁻¹ Λ Φ con Promax, con Z i dati standardizzati delle righe usate.

**Varianza con fattori correlati.** Con Promax i fattori si sovrappongono, quindi le loro somme dei quadrati non si sommano alla varianza comune. Il foglio della varianza dei fattori riporta per ogni fattore la somma dei quadrati dei carichi di struttura (la varianza spiegata dal fattore da solo), la somma dei quadrati dei carichi di pattern e la quota del fattore da solo; non c'è la quota cumulata. Il foglio della varianza comune riporta la varianza comune totale (somma delle comunalità, diag(Λ Φ Λᵀ)), la sua quota sul totale, la somma dei fattori presi da soli e la sovrapposizione, cioè la differenza fra le ultime due.

**Analisi parallela.** Metodo di Horn sugli autovalori della matrice di correlazione di Pearson (non di quella ridotta), con le stesse righe complete N e variabili p del modello. Ognuna delle B simulazioni estrae una matrice N × p di valori normali standard indipendenti da un proprio flusso PCG64 (`SeedSequence(seme).spawn(B)`), quindi la simulazione b non dipende da B: le prime 499 di 999 simulazioni sono quelle di 499. Le righe sono generate a blocchi di 2¹⁸ valori e la correlazione si accumula blocco per blocco, così la memoria resta piccola anche con molte righe. La soglia di ogni componente è il percentile scelto dei suoi autovalori simulati, con interpolazione lineare (`quantile` di R, tipo 7). La raccomandazione è il numero di componenti iniziali con autovalore osservato sopra la soglia, fermandosi alla prima che non lo è. Quando supera il limite di identificazione la sintesi riporta entrambi e un avviso lo dice; quando è 0 lo dice un avviso. I risultati sono uguali su ogni computer fino all'ultima cifra o quasi, perché la libreria di algebra lineare può cambiare gli arrotondamenti.

## Risultati

| Foglio | Contenuto |
|---|---|
| carichi | Carichi per fattore (il pattern con Promax), comunalità, unicità e indicazione del limite inferiore. |
| matrice di struttura | Solo con Promax: correlazioni delle variabili con i fattori (Λ Φ). |
| correlazioni fra fattori | Solo con Promax: Φ. |
| varianza dei fattori | Somma dei quadrati dei carichi, quota di varianza e quota cumulata per fattore; con Promax le grandezze descritte sopra. |
| varianza comune | Solo con Promax: varianza comune totale, quota, somma dei fattori da soli, sovrapposizione. |
| adattamento del modello | Righe usate e omesse, variabili, fattori, rotazione, discrepanza, χ², gradi di libertà, p, partenze, iterazioni Varimax, numero di condizione, stato. |
| adeguatezza campionaria | KMO per variabile e complessivo. |
| sfericità di Bartlett | χ², gradi di libertà, p. |
| autovalori | Autovalori di R, quota e quota cumulata: sono i dati dello scree plot. |
| analisi parallela | Se richiesta: autovalore osservato, media simulata, soglia e se lo supera, per componente. |
| sintesi dell'analisi parallela | Se richiesta: righe, variabili, simulazioni, percentile, seme, fattori raccomandati, limite di identificazione, fattori nel modello e una nota. |
| correlazioni osservate, riprodotte, residue | R, Λ Φ Λ' + Ψ (Φ = I senza Promax) e la loro differenza. |
| matrice di rotazione | Con Varimax e Promax: la matrice che porta dai carichi non ruotati pubblicati a quelli ruotati. |
| punteggi fattoriali | Se richiesti: riga di origine, identità, identificativo e un punteggio per fattore. |
| righe omesse | Solo se ce ne sono. |
| impostazioni | La ricetta, il metodo e il riferimento. |

A schermo si vedono tutte le cifre; Copia ed Esporta scrivono i valori memorizzati con precisione piena.

## Scree plot

Il grafico collegato mostra gli autovalori della matrice di correlazione, la linea tratteggiata dell'autovalore 1 e una linea verticale dopo il numero di fattori del modello. Con l'analisi parallela aggiunge la curva delle soglie, in arancione, con il percentile e il numero di simulazioni in legenda. È disegnato solo dai valori già memorizzati: aprirlo, cambiarne titolo o formato, esportarlo in PNG, SVG o PDF o metterlo in un layout non ripete la stima.

## Ricalcolo e riapertura

Ogni stima resta in memoria, indicizzata dalla matrice di correlazione, dal numero di righe e dal numero di fattori. Cambiare la rotazione, la potenza Promax, la tolleranza o i punteggi non ripete la massima verosimiglianza. Le simulazioni sono tenute a parte, indicizzate da N, p, B e seme (le ultime quattro serie): cambiare il percentile, la rotazione o il numero di fattori non simula di nuovo, e nemmeno spegnere e riaccendere l'analisi parallela. Una modifica di cella o un'esclusione di riga cambiano la matrice e fanno una nuova stima; Annulla e Ripeti tornano a stime già fatte senza ricalcolarle. Un progetto salvato si riapre con le stesse tabelle.

Stima e simulazioni girano in background con la barra di avanzamento (simulazione b di B) e si possono fermare con **Annulla** nella barra di stato: un calcolo annullato non lascia risultati parziali né simulazioni parziali in memoria.

## Prestazioni

Su 50.000 righe × 12 variabili con k = 3, Varimax e punteggi (`python tests/bench_factor_analysis.py`, container Linux): correlazione e controlli 0,045 s, stima 0,036 s, fogli con i punteggi 0,37 s, scree plot con PNG 0,11 s; una sola stima, nessuna nella ripetizione con cambio di rotazione.

Promax e analisi parallela (`python tests/bench_factor_promax.py`, stesso container):

| Caso | Stima + Promax | Simulazione | Memoria di picco | Cambio di percentile e rotazione | Annulla |
|---|---|---|---|---|---|
| 20.000 righe × 12 variabili, k = 3, B = 199 | 0,020 s | 0,77 s | 2,0 MiB | 0,12 s, nessuna stima, nessuna simulazione | 0,2 ms |
| 96 righe × 6 variabili, k = 2, B = 1.999 | 0,014 s | 0,33 s | 0,8 MiB | 0,023 s, nessuna stima, nessuna simulazione | 0,4 ms |

## Riferimenti

- Lawley D. N., Maxwell A. E. *Factor Analysis as a Statistical Method*, 2ª ed. Butterworths, 1971.
- Jöreskog K. G. Some contributions to maximum likelihood factor analysis. *Psychometrika* 32 (1967) 443–482.
- Kaiser H. F. The varimax criterion for analytic rotation in factor analysis. *Psychometrika* 23 (1958) 187–200.
- Hendrickson A. E., White P. O. Promax: a quick method for rotation to oblique simple structure. *British Journal of Statistical Psychology* 17 (1964) 65–70.
- Horn J. L. A rationale and test for the number of factors in factor analysis. *Psychometrika* 30 (1965) 179–185.
- R Core Team, `stats::factanal`, `stats::varimax`, `stats::promax` e `stats::quantile`.

## Non incluso

Altre rotazioni oblique (Oblimin, Geomin), stima a fattori principali o minimi residui, correlazioni policoriche, punteggi di Bartlett, analisi parallela sulla matrice di correlazione ridotta o su dati ricampionati.
