# Analisi fattoriale esplorativa

Scegli **Esplorazione e sintesi dei dati → Analisi fattoriale esplorativa** (subito dopo l'analisi delle componenti principali) quando più variabili numeriche dovrebbero dipendere da pochi fattori latenti comuni e vuoi stimare quanto ogni variabile dipende da ciascun fattore. La stima è di massima verosimiglianza sulla matrice di correlazione, come `factanal` di R; la rotazione è Varimax o nessuna. A differenza della [PCA](pca-reports.md), il modello separa per ogni variabile una parte comune (comunalità) e una parte propria (unicità).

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
| Rotazione | **Varimax** (predefinita) o **Nessuna**. Con un solo fattore non c'è nulla da ruotare. |
| Tolleranza Varimax | Visibile solo con Varimax. Predefinita 1e-05, come `varimax` di R; ammessi valori in (0; 0,01]. |
| Pubblica i punteggi fattoriali | Aggiunge il foglio dei punteggi, una riga per osservazione usata. |
| Mostra lo scree plot | Crea il grafico collegato degli autovalori. |

## Calcolo

**Stima.** Trama minimizza la discrepanza di massima verosimiglianza di `factanal` sulle unicità Ψ, con L-BFGS-B e limiti 0,005 ≤ ψ ≤ 1. I carichi non ruotati vengono dagli autovettori di Ψ^−½ R Ψ^−½. La ricerca parte da cinque punti fissi (il punto iniziale di R, (1 − k/2p)/diag(R⁻¹), poi 0,3, 0,6, 0,9 e metà del punto di R) e tiene il migliore: con gli stessi dati il risultato è sempre identico. Non si usano pseudoinverse né perturbazioni dei dati.

Gli esiti sono distinti nello stato del foglio **adattamento del modello**:

- **OK**;
- **Unicità al limite inferiore**: almeno una ψ vale 0,005 (caso di Heywood); la colonna «Al limite inferiore» del foglio carichi dice quale;
- **Matrice di correlazione mal condizionata**: numero di condizione oltre 10⁸; il risultato c'è, ma va letto con cautela;
- nessuna partenza converge: l'analisi non pubblica nulla e il messaggio lo dice.

**Test.** χ² = (n − 1 − (2p + 5)/6 − 2k/3) · discrepanza minima, con ((p − k)² − p − k) / 2 gradi di libertà, la stessa correzione di Bartlett di `factanal`.

**Varimax.** Rotazione ortogonale con normalizzazione di Kaiser. Con la tolleranza predefinita le iterazioni si fermano quando il criterio cresce meno di 1e-05 in termini relativi, esattamente come `varimax` di R: è la scelta che rende i numeri confrontabili con R. Quella regola si ferma un po' prima del massimo del criterio: in `due-fattori` i carichi a convergenza piena differiscono fino a 0,006 (44 iterazioni con 1e-05, 157 con 1e-10). Se ti serve il massimo, scegli una tolleranza più piccola, per esempio 1e-10.

**Ordine e segni.** I fattori sono ordinati per somma dei quadrati dei carichi decrescente (a parità, conta l'ordine delle colonne); in ogni fattore il carico di valore assoluto massimo è positivo. Punteggi e matrice di rotazione seguono lo stesso ordine e gli stessi segni.

**Punteggi.** Metodo di regressione di Thomson: punteggi = Z · R⁻¹ Λ, con Z i dati standardizzati delle righe usate.

## Risultati

| Foglio | Contenuto |
|---|---|
| carichi | Carichi per fattore, comunalità, unicità e indicazione del limite inferiore. |
| varianza dei fattori | Somma dei quadrati dei carichi, quota di varianza e quota cumulata per fattore. |
| adattamento del modello | Righe usate e omesse, variabili, fattori, rotazione, discrepanza, χ², gradi di libertà, p, partenze, iterazioni Varimax, numero di condizione, stato. |
| adeguatezza campionaria | KMO per variabile e complessivo. |
| sfericità di Bartlett | χ², gradi di libertà, p. |
| autovalori | Autovalori di R, quota e quota cumulata: sono i dati dello scree plot. |
| correlazioni osservate, riprodotte, residue | R, ΛΛ' + Ψ e la loro differenza. |
| matrice di rotazione | Solo con Varimax: la matrice che porta dai carichi non ruotati pubblicati a quelli ruotati. |
| punteggi fattoriali | Se richiesti: riga di origine, identità, identificativo e un punteggio per fattore. |
| righe omesse | Solo se ce ne sono. |
| impostazioni | La ricetta, il metodo e il riferimento. |

A schermo si vedono tutte le cifre; Copia ed Esporta scrivono i valori memorizzati con precisione piena.

## Scree plot

Il grafico collegato mostra gli autovalori della matrice di correlazione, la linea tratteggiata dell'autovalore 1 e una linea verticale dopo il numero di fattori del modello. È disegnato solo dagli autovalori già memorizzati: aprirlo, cambiarne titolo o formato, esportarlo in PNG, SVG o PDF o metterlo in un layout non ripete la stima.

## Ricalcolo e riapertura

Ogni stima resta in memoria, indicizzata dalla matrice di correlazione, dal numero di righe e dal numero di fattori. Cambiare la rotazione, la tolleranza o i punteggi non ripete la massima verosimiglianza. Una modifica di cella o un'esclusione di riga cambiano la matrice e fanno una nuova stima; Annulla e Ripeti tornano a stime già fatte senza ricalcolarle. Un progetto salvato si riapre con le stesse tabelle.

La stima si può annullare con **Annulla** nella barra di stato: un calcolo annullato non lascia risultati parziali.

## Prestazioni

Su 50.000 righe × 12 variabili con k = 3, Varimax e punteggi (`python tests/bench_factor_analysis.py`, container Linux): correlazione e controlli 0,045 s, stima 0,036 s, fogli con i punteggi 0,37 s, scree plot con PNG 0,11 s; una sola stima, nessuna nella ripetizione con cambio di rotazione.

## Riferimenti

- Lawley D. N., Maxwell A. E. *Factor Analysis as a Statistical Method*, 2ª ed. Butterworths, 1971.
- Jöreskog K. G. Some contributions to maximum likelihood factor analysis. *Psychometrika* 32 (1967) 443–482.
- Kaiser H. F. The varimax criterion for analytic rotation in factor analysis. *Psychometrika* 23 (1958) 187–200.
- R Core Team, `stats::factanal` e `stats::varimax`.

## Non incluso

Rotazioni oblique (Promax, Oblimin), stima a fattori principali o minimi residui, correlazioni policoriche, punteggi di Bartlett, analisi parallela per scegliere k.
