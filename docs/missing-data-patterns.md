# Profilo dei dati mancanti

[English](missing-data-patterns.en.md)

Prima di una regressione o di un modello multivariato, **Analizza → Profilo dei dati mancanti…** mostra in modo congiunto quali colonne causano la perdita di osservazioni e quali combinazioni di dati mancanti compaiono insieme sugli stessi soggetti.

1. Apri un foglio (per esempio `Profilo-dati-mancanti.alab`) e scegli **Analizza → Profilo dei dati mancanti…**.
2. Nella scheda **Variabili** seleziona due o più colonne nell’ordine desiderato (numeriche, categoriali, booleane o miste). Usa **Sposta su** / **Sposta giù** (o `Alt+Su` / `Alt+Giù`) per cambiare l’ordine della maschera. Facoltativamente scegli una colonna **Identificativo di riga**, usata solo per etichettare le righe nel dettaglio.
3. Nella scheda **Opzioni** imposta il **Massimo numero di pattern nel grafico** (predefinito `25`, fino a `500`) e scegli se creare il **grafico dei pattern**. Premi **OK** (`Invio`) per calcolare; `Esc` annulla e `F1` apre le scorciatoie.

## Regole di lettura dei dati

- `0`, `False` e qualunque testo non vuoto (compreso un simbolo `$`, come `Dose $`) sono osservazioni valide (`0` nella maschera).
- Le celle vuote (o contenenti solo spazi) e le celle escluse contano come mancanti (`1` nella maschera).
- Le righe interamente mancanti che fanno parte del foglio effettivo entrano nel denominatore `N`; le righe grafiche vuote oltre la fine del foglio restano escluse.
- Se sul foglio dati è attivo un filtro righe (**Visualizza → Filtra righe…**), le righe filtrate restano fuori dal denominatore e l’analisi si aggiorna automaticamente; se il filtro non lascia alcuna riga (`N = 0`), il riepilogo segnala denominatore nullo senza errori.

## Risultati, grafico e dettaglio delle righe sorgenti

L’analisi è persistente nel progetto `.alab`, si ricalcola una sola volta dopo una modifica nei dati sorgenti e produce quattro fogli risultato più il grafico collegato:

- **Riepilogo**: `N` righe incluse, complete, parziali, interamente mancanti, escluse dal filtro, celle vuote ed escluse, pattern distinti e combinazioni omesse dal grafico.
- **Per variabile**: `N` presenti, `N` mancanti (distinti in vuote ed escluse) e percentuali sulle righe incluse, nell’ordine scelto.
- **Pattern**: **tutti** i pattern osservati (mai troncati nei fogli o nell’esportazione CSV), ordinati per frequenza decrescente e poi per maschera in ordine lessicografico (`1 = mancante`), con frequenza, percentuale, cumulata e indicazione della presenza nel grafico.
- **Matrice di co-assenza**: matrice simmetrica dei conteggi di assenza congiunta per ogni coppia di variabili; la diagonale coincide con i totali mancanti per variabile.
- **Grafico dei pattern**: righe per pattern, colonne per variabile con doppia codifica accessibile (campitura e simbolo), barre di frequenza a fianco e dichiarazione esplicita di eventuali combinazioni omesse oltre il limite configurato.

Sia dal foglio **Pattern** (pulsante **Righe sorgenti…** o doppio clic su una riga) sia dal grafico collegato (pulsante **Dettaglio pattern…** o clic su una riga del grafico) si apre una **vista diagnostica in sola lettura** (nessuna imputazione). Il dettaglio riutilizza le identità di riga del foglio, mantenendo l’associazione corretta dopo filtri e riordini, distingue esplicitamente le celle **escluse** (`[Esclusa]`) da quelle **vuote** (`— (vuota)`) e segnala chiaramente se una riga o il foglio sorgente sono stati rimossi.
