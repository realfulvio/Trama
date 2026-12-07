# Densità sovrapposte (`Ridgeline plot`)

Il comando **Densità sovrapposte** (`Ridgeline plot`), disponibile in **Analizza → Grafici** (vicino a Raincloud), **Inserisci → Densità sovrapposte…** e **Nuovo grafico** (`Ctrl+G`), confronta più distribuzioni stimate tramite kernel gaussiano su una griglia comune lungo l’asse X, impilate verticalmente con base 0 crescente verso l’alto.

Il foglio dati di origine non viene mai modificato né riordinato.

## Struttura dei dati e ordine delle categorie

- **Lungo (`Long`)**: sceglie una colonna numerica (**Risposta**) e una colonna categoriale (**Gruppo**). Propone l’ordine di prima apparizione nel foglio e consente il riordino tramite **Su**, **Giù**, **Inverti** (e **Ripristina** o `Alt+Su`/`Alt+Giù`). L’ordine è salvato nella ricetta; se i gruppi nel foglio cambiano, il dialogo avvisa e valida la lista.
- **Largo (`Wide`)**: sceglie più colonne numeriche nello stesso foglio (**Variabili**), proposte nell’ordine delle colonne selezionate e riordinabili con **Su**, **Giù** e **Inverti**.
- **Valori mancanti, esclusioni e gruppi insufficienti**: le celle escluse o mancanti e le righe prive di etichetta di gruppo in modalità lungo vengono scartate e conteggiate. I gruppi con meno di 2 osservazioni valide sono segnalati nel foglio di riepilogo e omessi dal grafico; se nessun gruppo è disegnabile, il dialogo blocca l’esecuzione spiegando il motivo.

## Banda comune, griglia e resa grafica

- **Banda gaussiana comune (`Bandwidth`)**: in modalità **Automatica** usa $\text{SD}_{\text{aggregata}} \times N^{-1/5}$ (con SD campionaria e $N$ calcolati sui dati validi dei gruppi disegnabili); se vale zero, richiede una banda **Manuale** finita e positiva (che rende disegnabili anche gruppi costanti).
- **Griglia condivisa a 257 punti**: da $\min - 4h$ a $\max + 4h$ inclusi. Per ogni gruppo $i$ (base $0, 1, \dots, G-1$ crescente verso l’alto), la curva vale $i + \text{altezza} \times \text{densità} / \text{massimo globale}$, dove il massimo globale è calcolato su tutti i 257 punti di tutte le curve della ricetta (comprese quelle nascoste dallo stile).
- **Altezza e mediana**: l’altezza varia tra `0,5` e `2,0` (predefinita `1,4`); i riempimenti semitrasparenti mantengono leggibili le curve e le basi sottostanti. L’opzione **Mostra mediana** traccia il riferimento della mediana su ciascuna curva.
- **Interazione e stili**: passando il puntatore o cliccando su una curva viene mostrato un tooltip con nome letterale, $N$ e mediana. Colori personalizzati e visibilità seguono la chiave stabile della serie nell’Ispettore grafico; cambi di stile, titolo, ordine e altezza riusano i dati di densità già calcolati a parità di gruppi, valori e banda.

## Fogli di risultato e verifica

- **`Riepilogo densità sovrapposte`** (`Ridgeline summary`): `Group`, `N`, `Median`, `Bandwidth`, `Discarded`, `Plotted`, `Note`.
- **`Coordinate densità sovrapposte`** (`Ridgeline coordinates`): `Group`, `Index` (`0..256`), `X`, `Density` (non scalata), `Baseline`, `Y`.
- **`Impostazioni`** (`Settings`): parametri, conteggi delle righe scartate, dominio della griglia e massimo globale.
- Progetto sintetico riapribile (grafico modificabile + layout): `docs/examples/Densita-sovrapposte.alab`
- Test unitari e Qt:
  ```sh
  QT_QPA_PLATFORM=offscreen python -m unittest tests/test_ridgeline_plot.py tests/test_qt_ridgeline_plot.py tests/test_catalog.py
  ```
- Benchmark (50.000 righe in 8 gruppi):
  ```sh
  python tests/bench_ridgeline_plot.py
  ```
- Smoke Qt isolato:
  ```sh
  QT_QPA_PLATFORM=offscreen python -m trama_qt --smoke /tmp/trama-ridgeline-smoke --only qt-ridgeline-plot
  ```
