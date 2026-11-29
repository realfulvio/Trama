# ANCOVA estesa: interazioni, medie a valori scelti, pendenze semplici e profili di previsione

Questa guida riguarda le aggiunte all'**ANOVA multifattoriale** con covariate (interfaccia Classica). Le quattro parti condividono **un solo** adattamento ai minimi quadrati. Alla riapertura, la prima visita ai risultati o al grafico ricostruisce il calcolo dai dati e dalla ricetta salvati. Le visite successive e l’esportazione riusano il risultato disponibile. Una ricetta salvata prima di questa versione resta additiva e non ottiene nessuna delle tabelle nuove.

## 1. Interazioni con le covariate

In **Opzioni → Covariate** spunta una o due colonne numeriche. Compare l'elenco dei **termini di interazione**: covariata × fattore, covariata × due fattori (se l'interazione fra i fattori è nel modello) e covariata × covariata. Spuntando un termine si spuntano anche i termini inferiori che richiede (gerarchia forte); un termine inferiore non si può togliere finché un termine superiore lo richiede. Con più di due covariate il modello resta additivo.

- Ogni covariata è centrata sul suo riferimento e scalata dentro il calcolo; coefficienti, pendenze e valori a schermo sono sempre nelle unità del foglio.
- I fattori mantengono la codifica a somma zero e i test sono di **tipo III** (tipo I e II restano non disponibili con le covariate).
- Con i termini di interazione gli effetti principali sono **condizionali**: ognuno è l'effetto al riferimento di ogni covariata. Il dialogo lo dice.
- I nomi di colonne e livelli sono testo letterale: spazi, apici, parentesi e `×` vanno bene e non vengono mai letti come formula.
- Un modello senza rango pieno, una cella vuota o un calcolo annullato lasciano ricetta e risultati precedenti com'erano.

## 2. Medie a valori scelti delle covariate

Con le **Medie marginali stimate** attive, ogni covariata ha un campo **Valori** (più numeri separati da punto e virgola o spazio, con la virgola decimale). Un campo vuoto usa il riferimento. La tabella ha una riga per ogni combinazione dei valori e dei livelli dei fattori, con i valori delle covariate, stima, ES, gdl e intervallo di confidenza. I fattori non elencati sono mediati con peso uguale. **Outside observed range** segnala la combinazione il cui valore sta fuori dall'intervallo osservato in quella combinazione di fattori. Con due covariate la nota ricorda che gli intervalli marginali non dicono se la coppia sta nel supporto congiunto.

## 3. Pendenze semplici e confronti

In **Analisi con covariate → Pendenze semplici** scegli la covariata, i fattori che danno le righe e i valori a cui tenere fissa l'altra covariata. La tabella riporta la pendenza (unità del foglio per unità della covariata), ES, gdl, t, p e l'intervallo. **Confronta le pendenze** aggiunge tutte le coppie di livelli o ogni livello contro un livello di riferimento, con la direzione scritta nella tabella (**Level − Versus**) e un'opzione per invertirla. I p grezzi e quelli di **Holm** valgono dentro ogni famiglia (i confronti con gli stessi valori fissi). Gli intervalli sono intervalli t puntuali e la tabella lo dichiara.

## 4. Profilo di previsione e grafico collegato

**Analisi con covariate → Profilo di previsione**: la covariata sull'asse X, i gruppi (una curva ciascuno), i valori fissi dell'altra covariata, il numero di punti della griglia e l'intervallo X (vuoto = intervallo osservato). La banda è l'**intervallo di confidenza per la media** oppure l'**intervallo di previsione per una singola osservazione** (si somma la varianza residua). **Mostra le osservazioni complete** aggiunge le righe dei dati al foglio e al grafico. **Aggiungi un grafico collegato** disegna il foglio: i tratti punteggiati e la banda più chiara stanno fuori dall'intervallo osservato in quel gruppo. **Formato grafico**, zoom, esportazione PNG/SVG/PDF e salvataggio in `.alab` funzionano come per gli altri grafici. Cambiare la risposta o escludere una cella ricalcola le tabelle e ridisegna il grafico; se il calcolo fallisce il grafico è segnato con l'errore e resta visibile l'ultima figura valida.

Con etichette lunghe il grafico distribuisce le voci della legenda in meno colonne. Se serve più spazio, scorri la figura per leggere tutte le voci.

## Limiti

Al massimo 64 valori per covariata; 4096 righe per medie, pendenze e confronti; 2000 punti di griglia e 120.000 righe di profilo. Una richiesta più grande viene rifiutata con il numero di righe e il limite **prima** di adattare il modello.

## Come verificare

- `python tests/ancova_extended_reference.py` confronta ogni tabella con l'oracolo in R base (`tests/data/ancova-extended/oracolo.R`, tolleranza 1e-8 assoluta, 1e-7 relativa).
- `docs/examples/Ancova-estesa-bilanciato.alab` e `Ancova-estesa-sbilanciato.alab` si riaprono con ricetta, celle escluse e grafico collegato; `python tests/ancova_extended_projects.py check` li ricalcola contro l'oracolo.
- `python tests/bench_ancova_extended.py --window` misura 50.000 osservazioni.
