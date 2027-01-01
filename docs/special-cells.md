# Vai a celle speciali

Apri un foglio dati e scegli **Modifica → Vai a celle speciali…** (oppure premi **F5**). Il pannello individua celle **Vuote**, **Escluse**, **Numeri** e **Testo** sul foglio dati attivo senza modificare dati, esclusioni, filtri, cronologia di Annulla o appunti.

## Prova con un esempio

1. Apri [Vai a celle speciali](examples/Vai-a-celle-speciali.alab). Nel foglio **Celle** (12 righe × 5 colonne) apri il comando con **Modifica → Vai a celle speciali…** o **F5**.
2. Con ambito **Intero foglio**:
   - **Vuote** trova 7 celle (`B2`, `D2`, `C3`, `C6`, `D8`, `B9`, `C12`).
   - **Escluse** trova le 3 coordinate escluse (`B3`, `D5`, `C11`).
   - **Numeri** trova 31 valori numerici finiti, inclusi `0`, `-0`, `1,0000000000000002` in `D11` e i valori numerici esclusi (`D5`, `C11`).
   - **Testo** trova 22 stringhe non vuote, incluse `001` in `B3`, `NA` in `B4`, lo spazio singolo in `B5`, `0` in `B6` e `1e4` in `B10`.
3. Seleziona il blocco `B2:D10` e riapri il pannello: l’ambito **Selezione iniziale (`B2:D10`)** viene bloccato e conservato anche durante i salti.
4. Applica il filtro righe **Visibile = 1**, seleziona `B2:D10` e riapri il pannello:
   - Con **Solo righe visibili** attivo, **Vuote** elenca 5 celle (`B2`, `D2`, `C3`, `C6`, `D8`).
   - Con **Solo righe visibili** spento, le celle su righe filtrate (come `B9`) restano elencate con stato **Filtrata** ma vengono saltate durante la navigazione senza rimuovere il filtro.
5. Usa **Successiva** (`Invio` / `F3`), **Precedente** (`Maiusc+Invio` / `Maiusc+F3`), **Vai** o fai doppio clic su una riga dell’elenco per raggiungere la cella nella griglia. Il pannello mostra il riepilogo per colonna, la posizione corrente e la barra di dettaglio con nome colonna e valore completi senza troncamenti.
6. **Chiudi** chiude il pannello mantenendo selezionata la cella raggiunta. **Esc** interrompe una scansione in corso oppure, a riposo, chiude il pannello e ripristina selezione e posizione di scorrimento iniziali se il foglio non è cambiato.

## Regole di classificazione e aggiornamento

- La scansione esamina soltanto le celle reali di `DataSet.raw`, ignorando righe e colonne di espansione, intestazioni e colonne calcolate da formula.
- **Vuote** include `None`, valori mancanti `NA`/`NaN`/`NaT` e la stringa vuota `""`.
- **Numeri** include i valori numerici finiti (compresi `0` e `-0`) ed esclude booleani e infiniti.
- **Testo** include ogni stringa non vuota senza conversioni né taglio degli spazi. Date e booleani non vengono forzati né tra i numeri né tra il testo.
- **Escluse** agisce sulle coordinate escluse in modo ortogonale al tipo: un valore escluso compare sia in **Escluse** sia nella propria categoria di tipo.
- L’ordine dei risultati è per riga e poi per colonna (indirizzi A1 del foglio), con un solo esito per cella fisica anche con righe o colonne fisse attive.
- Qualsiasi modifica ai dati, alle esclusioni, alle formule, al filtro, all’ordine delle righe o al foglio rende obsoleti i risultati mostrati e blocca i salti finché non premi **Aggiorna**.
