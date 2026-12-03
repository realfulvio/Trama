# Risposta per soggetto (waterfall) (`Individual response waterfall`)

Il comando **Risposta per soggetto (waterfall)** (`Individual response waterfall`), disponibile in **Analizza → Grafici**, **Inserisci** e **Nuovo grafico** (`Ctrl+G`), ricerca rapida comandi e Galleria, traccia una barra indipendente per ogni soggetto valido a partire dallo zero (`0`). Non costruisce ponti cumulativi: ciascuna barra rappresenta il valore o la variazione di risposta individuale, con estensione sotto (o a sinistra) dello zero per i valori negativi.

Il foglio dati di origine non viene mai modificato né riordinato.

## Modalità di calcolo e gestione delle righe

- **Modalità valore** (`Value mode`):
  - **Valore già calcolato** (`Precalculated value`): legge direttamente una singola colonna numerica (**Valore** / `Value`).
  - **Differenza** (`Difference`): calcola $\text{Finale} - \text{Iniziale}$ da due colonne distinte (**Iniziale** e **Finale**). Sono ammessi valori iniziali nulli o negativi.
  - **Variazione percentuale** (`Percent change`): calcola $100 \times (\text{Finale} - \text{Iniziale}) / \text{Iniziale}$. Richiede $\text{Iniziale} > 0$.
- **Colonne facoltative**:
  - **ID**: etichetta letterale sull’asse delle categorie e nei report (`parse_math=False`). Eventuali identificativi ripetuti restano osservazioni distinte, sempre tracciate tramite `Source row` (indice fisico 1-based nel foglio). Se omessa o vuota su una riga, viene usato `Source row`.
  - **Gruppo** (`Group`) e **Colora per gruppo** (`Color by group`): se `Gruppo` è selezionata e `Colora per gruppo` è attivo (al più 48 gruppi distinti), le barre assumono colori stabili in base all’ordine di comparsa o all’ordine delle categorie del foglio, con una sola voce di legenda per gruppo.
- **Righe scartate (`Skipped`)**: ogni riga inutilizzabile viene omessa dal grafico e registrata nel foglio `Skipped` con il motivo specifico:
  - `Excluded` / `Esclusa`: riga/cella esclusa nel foglio dati (`Escludi celle`).
  - `Missing` / `Mancante`: cella vuota o mancante nelle colonne di ingresso richieste.
  - `Non-finite` / `Non finito`: valore non finito (`±inf`) o risultato non finito.
  - `Non-positive initial` / `Iniziale non positivo`: valore iniziale $\le 0$ in modalità `Percent change`.

## Ordinamento, pareggi, soglie e orientamento

- **Ordinamento** (`Sort order`):
  - `Descending` (predefinito): valori decrescenti.
  - `Ascending`: valori crescenti.
  - `Physical order`: ordine fisico delle righe nel foglio.
  - **Gestione dei pareggi**: sia in `Descending` sia in `Ascending`, a parità di valore calcolato viene sempre preservato l’ordine fisico crescente del foglio (`Source row` più basso prima).
- **Soglie facoltative**:
  - **Soglia inferiore** (`Lower threshold`) e **Soglia superiore** (`Upper threshold`) accettano numeri finiti (vuoto disattiva la soglia). Se entrambe sono impostate, è richiesto $\text{Soglia inferiore} < \text{Soglia superiore}$ (in caso contrario il dialogo mostra un errore mirato e blocca l’esecuzione).
  - La classificazione è inclusiva agli estremi: $\text{valore} \le \text{inferiore} \to \text{Sotto}$, $\text{valore} \ge \text{superiore} \to \text{Sopra}$, strettamente compreso $\to \text{Intermedia}$.
  - Quando attive, le soglie vengono disegnate come linee tratteggiate di riferimento con rispettive voci nella legenda e nell’Ispettore grafico.
- **Orientamento** (`Orientation`): `Vertical` (soggetti su $X$, valori su $Y$) e `Horizontal` (soggetti su $Y$ dall’alto al basso, valori su $X$), preservando ordinamento, segno, rango e linee di soglia.

## Tabelle di risultato, leggibilità e prestazioni

- **`Responses`**: `Source row`, `ID`, `Group`, `Input`, `Value`, `Rank`, `Class`. Tutti i numeri sono salvati a piena precisione `float64`; eventuali fattori in potenza di dieci sugli assi per scale estreme non alterano mai i valori in tabella o negli appunti.
- **`Skipped`**: `Source row`, `ID`, `Group`, `Reason`.
- **`Settings`**: parametri effettivi, conteggi per motivo di esclusione/scarto e riepilogo per classe di soglia.
- **Etichette e Ispettore**: sui grafici densi o stretti le etichette dei soggetti vengono diradate automaticamente in base alla dimensione dell’asse (`Locator`), mentre tutti i soggetti restano esatti sia sulle barre (`PolyCollection`) sia nel report. L’Ispettore grafico consente di modificare colori dei gruppi/classi/linee, legenda, titoli e font senza ricalcolare i dati.

## Esempio e verifica

- Progetto di esempio riapribile: `docs/examples/Cascata-risposta-individuale.alab`
- Test unitari e Qt:
  ```bash
  python -m unittest tests.test_waterfall_plot tests.test_qt_waterfall_plot tests.test_catalog
  ```
- Benchmark (50.000 soggetti × 5 gruppi con pareggi):
  ```bash
  python tests/bench_waterfall_plot.py
  ```
- Smoke Qt isolato:
  ```bash
  python -m trama_qt --smoke /tmp/trama-waterfall-smoke --only qt-waterfall-plot
  ```
