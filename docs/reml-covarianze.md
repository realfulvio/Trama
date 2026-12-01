# Covarianze eterogenee nel modello misto REML (CSH, ARH1, UN)

In **Analisi → Confronto tra gruppi → Modello a effetti misti (REML) → Opzioni → Struttura di covarianza**, oltre agli effetti casuali del soggetto e ad AR(1), ci sono tre modelli marginali per un solo fattore entro i soggetti (per esempio le visite):

| Struttura | Covarianza fra le visite i e j dello stesso soggetto | Parametri |
|---|---|---|
| Simmetria composta eterogenea (CSH) | DSᵢ·DSⱼ·ρ, una sola ρ fra −1/(q−1) e 1 | q + 1 |
| AR(1) eterogenea per visite ordinate (ARH1) | DSᵢ·DSⱼ·ρ^\|i−j\| sulle posizioni dell'ordine confermato | q + 1 |
| Non strutturata (UN) | qualsiasi matrice simmetrica definita positiva | q(q+1)/2 |

q è il numero di visite. I soggetti sono indipendenti; non c'è un'intercetta casuale. Con ARH1 una ρ negativa resta negativa alle distanze dispari e positiva a quelle pari.

## Dati

Valgono i formati del modello misto con **un** fattore entro i soggetti: tabella lunga (anche con visite mancanti) e misure ripetute in colonne. I fattori tra soggetti restano negli effetti fissi. Ogni soggetto deve avere al massimo una riga per visita: le righe doppie vengono segnalate sul campo Soggetto con il conteggio e un esempio, prima del calcolo.

## Ordine delle visite

Il riquadro **Ordine delle visite** propone l'ordine naturale (V1, V2, V10, V11 anche se le righe del foglio sono mescolate). Su e Giù, oppure Alt+Su e Alt+Giù, lo cambiano.

* **ARH1** usa la distanza fra le posizioni: l'ordine va confermato. Una visita saltata da un soggetto mantiene la sua distanza.
* **CSH** e **UN** non dipendono dall'ordine: serve solo per righe e colonne delle tabelle e del grafico.

Sotto l'elenco una nota riporta i soggetti parziali, le risposte escluse e i gradi di libertà dei test (N − rango(X)). Con UN elenca anche le coppie di visite mai osservate nello stesso soggetto, perché la loro covarianza non si può stimare.

## Stima

REML con effetti fissi alle medie di cella (fattoriale completo) stimati per GLS. La covarianza degli effetti fissi è (XᵀV⁻¹X)⁻¹ alla stima REML. Le medie, i confronti e i test di tipo III sono **test di Wald con gdl residui approssimati N − rango(X)**; Satterthwaite e Kenward–Roger restano per gli effetti casuali del soggetto.

La log-verosimiglianza ristretta segue `nlme::gls(method = "REML")`, quindi AIC = −2ℓ + 2k e BIC = −2ℓ + k·log(N − rango(X)), dove k conta effetti fissi e parametri di covarianza.

I soggetti con le stesse visite e le stesse celle condividono le statistiche sufficienti: il calcolo non costruisce mai una matrice N × N.

## Risultati

Oltre ai fogli consueti (Modello, Effetti fissi, Stime fisse, Medie marginali stimate, Confronti multipli, Soggetti):

* **Varianze per visita**: posizione, osservazioni, varianza e DS.
* **Covarianza tra visite** e **Correlazione tra visite**: matrici q × q nell'ordine confermato.
* **Coppie di visite**: per ogni coppia la distanza, i soggetti con entrambe le visite, covarianza e correlazione.
* **Covarianza degli effetti fissi**: la matrice completa delle medie di cella.
* **Confronto delle strutture**: CSH, ARH1 e UN sugli stessi dati e con lo stesso disegno fisso, con log-verosimiglianza ristretta, parametri, N effettivo, AIC, BIC e ΔAIC.

Il foglio Modello riporta struttura, stato, ordine delle visite, ρ (CSH e ARH1), rango di X, gdl residui, log-verosimiglianza ristretta, AIC e BIC con il numero di parametri e la numerosità effettiva. Tutti i numeri sono a piena precisione.

Quando la stima non è disponibile, lo stato dice perché e i conteggi restano: gdl residui nulli, nessuna variabilità, visita senza osservazioni, nessun soggetto con due visite, solo distanze pari (ARH1), coppie senza informazione (UN, con l'elenco), correlazione o DS al limite, matrice al limite della definitezza positiva, mancata convergenza.

## Grafico

**Opzioni → Grafico** sceglie fra le **medie marginali stimate** e la **matrice di correlazione delle visite**, nello stesso ordine delle tabelle (fino a sei visite i valori sono scritti nelle celle, con le cifre della tabella). Se il fit non è disponibile, il grafico mostra lo stesso stato del report. Cambiare grafico o struttura riusa i fit già calcolati sugli stessi dati.

## Verifiche

* Oracolo R (`nlme::gls` con `corCompSymm`, `corAR1`, `corSymm` e `varIdent`): tre dataset con quattro visite, nove fit, 1374 valori. Con le tolleranze del verificatore coincidono 1367 valori; i 7 restanti (dati affini, UN e ARH1) sono punti in cui `nlminb` di R si ferma presto sul profilo piatto: Trama ha una log-verosimiglianza ristretta più alta e R con `optim` arriva ai suoi valori (1374 su 1374 con l'oracolo stretto).
* Risposte trasformate 1000 + 3,25·y: medie, SE, covarianze e log-verosimiglianza si trasformano esattamente.
* UN su sei visite contro la verosimiglianza densa N × N.
* 50.529 righe (13.100 soggetti, 8 blocchi di visite): circa 0,6–0,8 s per fit e meno di 10 MB di memoria di lavoro.
