# Ordinare le righe in Classica Qt

Apri **Modifica → Ordina righe…** oppure fai clic destro sull’intestazione della prima colonna da usare e scegli **Ordina righe…**. Il comando sposta intere righe, incluse quelle nascoste da un filtro.

## Esempio con tre livelli

Apri `Ordina-righe-piu-livelli.alab` e scegli il foglio **Lotti e dosi**.

1. Scegli **lotto** in ordine crescente.
2. Con **Aggiungi livello** scegli **dose** in ordine decrescente. All’interno dello stesso lotto vedrai prima la dose più alta.
3. Aggiungi **tempo** in ordine crescente. A parità di lotto e dose, la misura più precoce viene prima.

L’anteprima mostra le prime dieci righe con i valori formattati, i numeri di riga originali e il totale delle righe che cambieranno posizione. Le prime due osservazioni dell’esempio sono R04 e R06. Hanno le stesse chiavi e mantengono l’ordine iniziale.

Usa fino a cinque colonne diverse. Cambia la priorità con **Su** e **Giù** o con **Alt+↑** e **Alt+↓**. Premi **Invio** per applicare, **Esc** per uscire senza modificare il foglio e **F1** per consultare le scorciatoie.

## Cosa succede ai dati

- I valori mancanti vengono dopo quelli presenti per ciascun livello, anche in ordine decrescente. Il testo viene confrontato senza distinguere maiuscole e minuscole.
- Le celle escluse conservano il loro valore ai fini dell’ordinamento. Esclusioni, stili, altezze e identità dei punti seguono le osservazioni.
- Le colonne calcolate non possono essere chiavi di ordinamento. Dopo lo spostamento, Trama aggiorna le formule e le analisi collegate.
- **Ctrl+Z** annulla l’intera operazione e **Ctrl+Y** la ripete. Se le righe sono già in ordine, lo storico resta invariato. Se il foglio cambia durante l’anteprima, riapri la finestra per aggiornare l’ordine proposto.
