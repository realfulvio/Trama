# Analisi discriminante lineare

**Analizza → Analisi multivariata → Analisi discriminante lineare…** (inglese: *Linear discriminant analysis…*; nell'elenco delle analisi è l'ultima voce di *Esplorazione e sintesi dei dati*) impara a riconoscere classi già note da alcune misure numeriche. Per ogni riga dà la probabilità di ciascuna classe e la classe più probabile. Può misurare quanto sbaglia con una **validazione per fold** e classificare le righe di un **secondo foglio** del progetto.

È disponibile nell'interfaccia Classica Qt. La ricetta si salva nel progetto (`.alab`) e il risultato segue le modifiche ai fogli; le tabelle si esportano in CSV, il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Analisi-Discriminante.alab`.

## Il modello

Una **colonna della classe** (da 2 a 20 classi) e da **2 a 32 predittori** numerici distinti. Si assume che dentro ogni classe i predittori seguano una normale con media propria e **una sola covarianza, comune a tutte le classi**. Il punteggio di una classe è

log(priori) − ½ (x − media)ᵀ S⁻¹ (x − media)

con S la covarianza entro le classi divisa per *righe − classi*. Le probabilità si ottengono dai punteggi e sommano a 1. A parità di punteggio vince la classe elencata per prima.

Le classi restano nell'ordine in cui compaiono fra le righe utilizzabili, scritte come nel foglio, spazi e simboli compresi.

### Probabilità a priori

- **Empiriche** (proposte): la quota di ogni classe nelle righe usate. Vanno bene se il campione riflette quanto le classi sono frequenti.
- **Uniformi**: la stessa probabilità per ogni classe. Servono quando le numerosità sono state scelte, per esempio 50 casi e 50 controlli di una condizione rara.

Le priori spostano le probabilità, non le medie né la covarianza: cambiarle non ripete la stima. Nell'esempio il caso E04 passa da 0,505 a 0,449 per la classe Zeta.

## Accuratezza apparente e fuori fold

La **classificazione apparente** usa il modello sulle stesse righe che lo hanno stimato, quindi è ottimistica. La **classificazione fuori fold** assegna ogni gruppo di righe con medie, covarianza e priori stimate solo sugli altri gruppi, e dice meglio che cosa aspettarsi da casi nuovi. Nell'esempio, con 21 righe e 3 fold:

| | Classificate bene | Accuratezza | Media dei richiami |
| --- | ---: | ---: | ---: |
| Apparente | 19 su 21 | 0,905 | 0,917 |
| Fuori fold | 15 su 21 | 0,714 | 0,708 |

Il **richiamo** di una classe è la quota delle sue righe riconosciute. La media dei richiami pesa tutte le classi allo stesso modo, anche quando una è molto più numerosa.

I fold vengono da una colonna del foglio, con **da 2 a 10 gruppi**. Trama non li crea e non scarta righe per farli tornare: una riga utilizzabile senza fold ferma l'analisi con il numero della riga. Fuori da ogni fold ogni classe deve avere almeno due righe e la covarianza deve essere stimabile; altrimenti il messaggio dice quale fold e quale classe, e non si ripiega sulla classificazione apparente. Se più righe vengono dallo stesso soggetto, mettile nello stesso fold.

## La finestra

**Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** e **Maiusc+Tab** passano per tutti i campi.

1. **Dati.** *Colonna della classe*, elenco dei *Predittori* (spunta, *Su* e *Giù* per l'ordine), *Etichette di riga*. Sotto si legge quante righe sono utilizzabili, quante scartate e quante ne ha ogni classe. Una colonna di testo compare fra i predittori se la maggior parte delle celle si legge come numero.
2. **Opzioni.** *Probabilità a priori* e *Grafico discriminante collegato*.
3. **Validazione.** *Validazione per fold* e *Colonna dei fold*. La colonna scelta resta memorizzata anche se spegni la validazione.
4. **Nuovi casi.** *Foglio dei nuovi casi*, tabella predittore → colonna, *Associa per nome*, *Etichette di riga dei nuovi casi*. La classe non serve. Le colonne con lo stesso nome sono proposte e si possono cambiare; due predittori non possono leggere la stessa colonna.

Una colonna ha un solo ruolo: sceglierla come classe o fold la toglie dai predittori, e viceversa. Un errore riporta alla pagina e al campo giusti con tutte le scelte al loro posto.

## Righe usate e scartate

Contano la classe e i predittori scelti. Una riga è **Esclusa** se una di quelle celle è esclusa, **Incompleta** se ne manca una, ha un **Valore non valido** se un predittore contiene testo o un numero non finito, **Usata** altrimenti, in quest'ordine. Nulla viene imputato. Le righe scartate restano in tabella, al loro posto, con il motivo; lo stesso vale per i nuovi casi. Il filtro delle righe cambia solo la vista: le righe nascoste sono usate, come nelle altre analisi.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo** | colonne e priori scelte, righe usate e scartate per motivo, gradi di libertà, assi, accuratezza e media dei richiami, apparenti e fuori fold, nuovi casi classificati |
| **Classi** | righe usate e priori effettiva di ogni classe |
| **Medie per classe**, **Covarianza comune** | il modello, nelle unità del foglio |
| **Classificazione apparente**, **Classificazione fuori fold** | una riga per ogni riga del foglio: riga di origine, identità, etichetta, esito, classe osservata e predetta, tutte le probabilità, motivo dello scarto |
| **Matrice di confusione apparente** e **fuori fold** | classi osservate in riga, predette in colonna, richiamo |
| **Nuovi casi**, **Associazione delle colonne** | probabilità e classe di ogni riga del secondo foglio, oppure il motivo per cui mancano; le colonne lette |
| **Assi discriminanti**, **Coefficienti discriminanti** | varianza fra le classi lungo ogni asse e sua quota; coefficienti nelle unità del foglio e standardizzati entro le classi |
| **Punteggi discriminanti** | le coordinate LD1, LD2, … delle righe usate e dei nuovi casi |
| **Note** | metodo, convenzioni, limiti |

A schermo, negli appunti e nei file i numeri conservano **tutte le cifre**.

### Il grafico

Mostra **LD1 e LD2** del modello completo: simboli pieni per le righe usate, nel colore della classe osservata; simboli vuoti per i nuovi casi, nel colore e nella forma della classe predetta. Con due classi l'asse è uno solo e ogni classe ha una **fascia**; l'altezza dentro la fascia serve solo a separare i punti. Tutti i punti sono disegnati, anche con decine di migliaia di righe.

Un clic su un punto ne legge riga e valori; un doppio clic, o **Mostra riga di origine**, apre la riga nel suo foglio: quello del modello per le righe usate, quello dei nuovi casi per gli altri. Funziona anche dalle tabelle con una riga per osservazione, e dopo aver riordinato i fogli.

Il segno di un asse è una convenzione: qui il coefficiente standardizzato più grande in valore assoluto è positivo. Un altro programma può mostrare lo stesso grafico specchiato.

## Quando la stima viene ripetuta

| Modifica | Effetto |
| --- | --- |
| una cella usata o un'esclusione nella classe o nei predittori | si rifanno il modello e i fold che contengono la riga |
| predittori, colonna della classe, colonna dei fold | nuove stime solo per i campioni mai visti |
| priori, foglio dei nuovi casi, colonne associate, etichette | **nessuna stima** |
| grafico, stile, lingua | **nessuna stima** |
| Annulla / Ripeti, riapertura nella stessa sessione | risultato già calcolato, **nessuna stima** |

Il progetto salva la ricetta, non le tabelle: dopo aver riavviato Trama la prima apertura calcola una volta. Rinominare il foglio dei nuovi casi mantiene il collegamento; se rinomini una sua *colonna*, la finestra la segnala come mancante e la fa scegliere di nuovo. Se il foglio manca (progetto incompleto), il modello resta valido e i nuovi casi non vengono mostrati, mai con valori vecchi.

## Quando Trama rifiuta

- **Meno di due classi** o meno di due righe utilizzabili in una classe.
- **Righe insufficienti** per la covarianza: servono almeno tante righe in più delle classi quanti sono i predittori.
- **Predittore costante** dentro ogni classe, o **combinazione lineare** degli altri. Il messaggio lo nomina. Trama non aggiunge correzioni nascoste alla covarianza.
- **Fold** mancanti, meno di 2 o più di 10, o tali da togliere una classe al modello.

Una riga del secondo foglio non classificabile non ferma mai le altre. Il calcolo si può annullare in ogni momento e non lascia risultati a metà.

## Limiti

- Con covarianze molto diverse fra le classi le probabilità possono essere poco affidabili, anche se la classe predetta è spesso giusta.
- Le probabilità sommano sempre a 1 fra le classi note: un caso che non appartiene a nessuna riceve comunque una classe. Guarda dove cade nel grafico.
- La validazione vale per il modello scelto prima di guardarla. Provare molti insiemi di predittori e tenere il migliore la rende di nuovo ottimistica.

## Prestazioni e verifica

Due fogli da 50.000 righe, 8 predittori, 4 classi e 5 fold: circa 0,6 s per tutto il calcolo, 0,5 s per le sole previsioni, 62 MiB di memoria di picco (Linux, 4 core, `python tests/bench_lda.py`). Nessuna inversa esplicita e nessuna matrice righe × righe.

Le probabilità dei casi in `tests/data/lda/` coincidono con quelle di `lda` del pacchetto MASS di R entro 1e-9, gli assi a meno del segno (`oracolo.R`, `oracolo-assi.R`). R serve solo per le verifiche, non a Trama.
