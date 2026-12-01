# PCA: osservazioni supplementari

Le **osservazioni supplementari** sono righe di un altro foglio di lavoro che vengono collocate nello spazio di una
**Analisi delle componenti principali** già stimata. Ricevono i punteggi sulle componenti trattenute e si possono
disegnare nel grafico dei punteggi, ma **non cambiano mai la stima**: autovalori, autovettori, carichi, punteggi delle
righe di stima, criteri di ritenzione, regioni del campione e report vengono solo dal foglio dell'analisi.

## Come si usa (Classica)

1. Apri il foglio con i dati di stima e scegli **Analisi → Analizza dati… → Analisi delle componenti principali**.
2. Nella scheda **Variabili** spunta le variabili della PCA come sempre.
3. Nella scheda **Supplementari**:
   - attiva **Osservazioni supplementari**;
   - scegli il **Foglio supplementare** (un altro foglio di dati del progetto);
   - nella mappa associa a ogni **variabile** della PCA una **colonna** del foglio supplementare. Le colonne con lo
     stesso nome vengono proposte; ogni altra associazione è esplicita. L'ordine delle colonne del foglio non conta.
     La colonna **Controllo** segnala subito *Non assegnata*, *Colonna assente* o *Assegnata due volte*, e OK resta
     bloccato con il fuoco sulla prima riga da correggere;
   - facoltativo: la **Colonna etichette supplementari** (per esempio `ID`) e **Mostra le osservazioni
     supplementari** nel grafico.
4. **Esegui analisi**.

Tab passa da un controllo all'altro anche dentro la mappa, Invio conferma il dialogo, Esc lo chiude senza modifiche,
F1 apre le scorciatoie da tastiera.

## Che cosa si ottiene

- **Punteggi supplementari**: una riga per ogni riga non vuota del foglio supplementare, con **Riga di origine**
  (posizione nel foglio, da 1), **Identità di riga** (l'identità stabile della riga nel foglio, che non cambia se le
  righe vengono spostate), l'eventuale **Etichetta**, i punteggi delle componenti trattenute e l'**Esito**. Due righe
  con la stessa etichetta restano due righe distinte.
- Una riga con un valore mancante, escluso o non numerico in una colonna associata resta nella tabella senza punteggi,
  e l'esito nomina la variabile e la colonna (per esempio *Valore mancante in "Massa" (colonna "Weight")*). Le altre
  colonne del foglio, anche di testo, sono ammesse e ignorate.
- **Mappa supplementare**: quale colonna legge ogni variabile.
- Nel grafico dei **punteggi** (e nel **biplot**, con la stessa scala delle righe) le osservazioni supplementari sono
  rombi vuoti con una voce di legenda propria. Non entrano in gruppi di colore né in ellissi o inviluppi.

Se la selezione trattiene meno componenti, la tabella perde solo le colonne in più: i valori delle altre non cambiano.
Con una sola componente trattenuta il report funziona lo stesso.

## Il calcolo

Per ogni riga completa: `punteggio = ((x − media) / divisore) · V`, con la media delle righe di stima, il divisore
uguale alla deviazione standard campionaria (n − 1) se **Standardizza** è attivo e a 1 altrimenti, e `V` gli
autovettori con lo stesso segno dei punteggi di stima (il coefficiente di modulo massimo positivo, oppure le direzioni
salvate di un progetto importato). Una riga uguale alla media cade nell'origine; una riga uguale a una riga di stima ne
riceve i punteggi. È il `predict` di `prcomp` di R con la stessa convenzione di segno.

## Ricalcolo, Annulla e progetti

- Se modifichi **solo il foglio supplementare** si ricalcola la proiezione con la stima già fatta (nessuna nuova PCA).
- Se modifichi il **foglio di stima** la PCA si stima di nuovo **una volta**.
- Annulla/Ripeti di una modifica ai dati riporta la proiezione allo stato precedente in un passo.
- La ricetta (foglio, mappa, etichette, grafico) si salva nel `.alab` e si riapre identica. Se rinomini il foglio
  supplementare la ricetta segue il nuovo nome. Se una colonna associata sparisce, o il foglio manca, il dialogo la
  mostra come *(mancante)* e chiede una nuova associazione prima di calcolare.
- Una PCA salvata senza questa opzione non acquista nessuna chiave nuova e dà gli stessi risultati di prima.

## Limiti

Fino a 1.000.000 di righe nel foglio supplementare. Le osservazioni supplementari non hanno contributi né correlazioni
nei report e non entrano nella regressione sulle componenti principali.

## Come verificare

- `Rscript tests/data/pca_supplementary/oracolo.R` ricontrolla `atteso.csv` (con e senza standardizzazione).
- `python -m unittest tests.test_pca_supplementary` confronta Trama con R a 1e-8 assoluto e relativo.
- `docs/examples/PCA-osservazioni-supplementari.alab` si riapre con i due fogli, la mappa e il grafico.
- `python tests/bench_pca_supplementary.py` misura 50.000 righe nuove.
