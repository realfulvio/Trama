"""Captions for the exact conditional Cochran–Armitage fields."""

EN = {
    "trend.field.method": "Trend method",
    "trend.field.alternative": "Trend alternative",
    "trend.choice.exact": "Exact conditional",
    "trend.choice.increasing": "Increasing",
    "trend.choice.decreasing": "Decreasing",
    "trend.note.dialog": "Scores run from 0 to the number of levels minus 1, in the confirmed order. "
                         "The exact test conditions on both margins and does not expand the counts into rows. "
                         "It stops before the recursion when the estimated updates exceed 1,000,000, "
                         "and only an explicit choice of Normal leaves that limit. "
                         "A saved order that no longer matches the rows has to be confirmed.",
    "trend.error.order": "Confirm the level order. The rows are no longer the saved list.",
    "trend.error.event": "Choose the event from the two outcome columns.",
    "trend.error.method": "Choose Normal or Exact conditional.",
    "trend.error.alternative": "Choose Increasing, Decreasing or Two-sided.",
    "trend.note.budget": "Exact conditional exceeded 1000000 updates, so the permutation p is empty.",
}

IT = {
    "trend.field.method": "Metodo della tendenza",
    "trend.field.alternative": "Alternativa della tendenza",
    "trend.choice.exact": "Esatto condizionato",
    "trend.choice.increasing": "Crescente",
    "trend.choice.decreasing": "Decrescente",
    "trend.note.dialog": "I punteggi vanno da 0 al numero di livelli meno uno, nell’ordine confermato. "
                         "Il test esatto condiziona entrambi i margini e non espande i conteggi in righe. "
                         "Si ferma prima della ricorsione se gli aggiornamenti stimati superano 1.000.000, "
                         "e solo una scelta esplicita di Normale esce da quel limite. "
                         "Un ordine salvato che non coincide più con le righe va confermato.",
    "trend.error.order": "Conferma l’ordine dei livelli. Le righe non sono più l’elenco salvato.",
    "trend.error.event": "Scegli l’evento fra le due colonne di esito.",
    "trend.error.method": "Scegli Normale o Esatto condizionato.",
    "trend.error.alternative": "Scegli Crescente, Decrescente o Bilaterale.",
    "trend.note.budget": "L’esatto condizionato supera 1000000 aggiornamenti, quindi il p di permutazione resta vuoto.",
}
