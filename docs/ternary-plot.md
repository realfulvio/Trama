# Grafico ternario interattivo (`Ternary plot`)

Il comando **Grafico ternario…** (`Ternary plot`), disponibile in **Inserisci → Grafici speciali → Grafico ternario…**, nella sezione **Grafici** (**Nuovo grafico**, `Ctrl+G`, **Analizza → Grafici**) e nella **ricerca comandi**, rappresenta composizioni a tre parti su un triangolo equilatero isometrico con navigazione interattiva alle righe del foglio dati.

Il foglio dati sorgente non viene mai modificato né riordinato. Ogni osservazione conserva la propria identità persistente di riga anche in presenza di ID duplicati, punti coincidenti o riordini del foglio.

## Scheda Dati

- **Vertice sinistro (A)** (`Left (A)`), **Vertice destro (B)** (`Right (B)`) e **Vertice alto (C)** (`Top (C)`): tre colonne numeriche distinte.
- **Scambia A ↔ B** e **Ruota A → B → C**: invertono o ruotano ciclicamente l’assegnazione ai vertici (`A, B, C → B, C, A`) mantenendo intatte le identità delle colonne.
- **Gruppo (facoltativo)** (`Group`): distingue i gruppi con colore e simbolo differenti e aggiunge la legenda.
- **ID etichette (facoltativo)** (`ID`): colonna usata per identificare i punti nel selettore, nelle tabelle e nelle etichette opzionali sul grafico.
- **Riepilogo e anteprima in tempo reale**: prima di applicare, il dialogo mostra sempre i conteggi delle righe valide e scartate (distinguendo `escluse`, `mancanti`, `non finite`, `negative`, `somma nulla`) insieme a un’anteprima ampia. Se non resta alcuna riga valida, segnala il problema sul campo senza creare figure fittizie.

## Normalizzazione, scarti e geometria

- **Righe scartate**: una riga con almeno una cella esclusa (`excluded`), vuota/mancante (`missing`, mai trasformata in zero), non finita (`non_finite`), negativa (`negative`) o a somma nulla (`zero`) non produce un punto e compare nella tabella **Righe scartate** con riga sorgente, ID e causa. Lo zero in una o due parti è valido.
- **Normalizzazione sicura**: ogni terna valida $(a_0, b_0, c_0)$ è riscalata preventivamente per $m = \max(a_0, b_0, c_0)$ e poi normalizzata per la somma, così da evitare overflow e underflow anche con valori estremi (`1e200`, `1e-200`, `1e308`) e garantire coordinate identiche per terne proporzionali.
- **Coordinate del triangolo equilatero**: per $a + b + c = 1$:
  $$x = b + \frac{c}{2}, \qquad y = \frac{\sqrt{3}}{2} c$$
  con assi isometrici (`aspect = equal`), linee di griglia a quota costante parallele al lato opposto, tacche orientate nel verso delle rispettive linee di griglia e margini che impediscono il taglio dei marcatori sui vertici e sui lati.

## Scheda Aspetto e cache

- **Scala degli assi** (`Scale`): **Percentuale (0–100%)** (predefinita) oppure **Frazioni (0–1)**.
- **Passo della griglia** (`Grid step (%)`): `10%`, `20%` (predefinito) o `25%`.
- **Mostra etichette ID sui punti** (`Show ID labels`): visualizza le etichette accanto ai punti (con limite di leggibilità automatico sui grandi insiemi).
- **Riuso della cache**: i soli cambi estetici (scala, passo della griglia, etichette ID, colori/visibilità nell’Ispettore grafico) ridisegnano il grafico senza rieseguire la normalizzazione. Le modifiche ai dati inclusi, alle esclusioni, alle colonne o alla rotazione invalidano la cache e ricalcolano.

## Tabelle collegate, punti coincidenti e grandi insiemi

- **Tabelle del risultato**:
  - **`Coordinate`** (`Coordinates`): `Riga sorgente`, `ID`, valori originari `A`, `B`, `C`, quote normalizzate `Quota A`, `Quota B`, `Quota C`, `x`, `y` e `Gruppo`, a piena precisione `float64`.
  - **`Righe scartate`** (`Skipped`): `Riga sorgente`, `ID`, valori originari, `Codice` canonico (`excluded`, `missing`, `non_finite`, `negative`, `zero`) e `Motivo`.
  - **`Impostazioni`** (`Settings`): riepilogo dei parametri e dei conteggi.
- **Selettore interattivo e punti coincidenti**:
  - Un clic sul triangolo (oppure i comandi da tastiera **Precedente** / **Successivo**, Frecce sinistra/destra, `Esc`) interroga l’indice spaziale (`cKDTree`) ed elenca **tutte** le osservazioni coincidenti o sovrapposte sotto il marcatore, mantenendo sempre `Riga` e `ID` distinti.
  - Scegli una riga nella tabella dei candidati e premi **Vai al foglio** (o doppio clic / `Invio`) per selezionare la riga fisica esatta nel foglio dati, seguendo la riga reale anche dopo un riordino.
  - Se un filtro di sola vista nasconde la riga scelta, Trama avvisa senza spostare la selezione su una riga diversa; il filtro di sola vista non altera l’analisi.
  - Dopo modifiche ai dati o ricalcoli, nessuna selezione obsoleta resta ancorata a una riga diversa.
- **Prestazioni, esportazione e progetto `.alab`**:
  - Anche su 50.000 righe il grafico usa una singola collezione vettoriale per gruppo (nessun artista o widget per riga), una tabella candidati virtuale e un overlay di evidenziazione schermo escluso dalle esportazioni.
  - L’esportazione in `SVG` e `PDF` mantiene testi e griglia vettoriali (nessuna rasterizzazione) e preserva il triangolo equilatero sia al ridimensionamento sia nei layout piccoli.
  - Ricetta e stile del grafico sopravvivono al salvataggio e alla riapertura di `.alab` e alla modifica dei parametri con Annulla/Ripeti.

## Esempio e verifica

- Progetto di esempio riapribile: `docs/examples/Grafico-ternario.alab`
- Test unitari e Qt:
  ```sh
  python -m unittest tests.test_ternary_plot tests.test_qt_ternary_plot tests.test_catalog
  ```
- Estrattore oracolo (motore e finestra Classica Qt):
  ```sh
  python -m tests.extract_ternary_oracle engine /percorso/dati motore.json
  python -m tests.extract_ternary_oracle window /percorso/dati finestra.json
  ```
