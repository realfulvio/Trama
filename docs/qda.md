# Analisi discriminante quadratica

**Analizza → Analisi discriminante quadratica…** assegna ogni osservazione a una delle classi note. Scegli questo modello quando la dispersione o la relazione tra predittori può cambiare da una classe all’altra. Se vuoi stimare una sola matrice di covarianza per tutte le classi, vedi [Analisi discriminante lineare](lda.md).

## Prova con il progetto di esempio

1. Apri [Discriminante quadratica](examples/Discriminante-quadratica.alab). In **Dati** la colonna Classe identifica i gruppi, X e Y sono i predittori e ID identifica i punti.
2. Guarda la riga E07 dei nuovi casi. Con le probabilità a priori empiriche il modello sceglie Zeta. In **Opzioni** passa a **Uniformi** e ripeti il calcolo. La previsione diventa `B $`. Le osservazioni usate per stimare il modello sono le stesse.
3. In **Validazione**, Fold assegna ciascuna riga a uno dei tre gruppi. Leggi la matrice delle previsioni fuori campione per valutare la classificazione su righe escluse dalla stima. Le righe della matrice sono le classi osservate, le colonne quelle previste.
4. In **Nuovi casi** X corrisponde ad AltX e Y ad AltY, anche se le colonne sono in ordine inverso. E08 resta senza previsione perché manca AltX. La motivazione compare nella sua riga.

## Come leggere i risultati

Scegli da 2 a 32 predittori numerici e da 2 a 20 classi. In ogni classe occorrono più righe utilizzabili che predittori e i predittori centrati devono essere linearmente indipendenti. La regola vale anche in ogni campione di addestramento. Trama distingue righe escluse, incomplete e con valori non validi. Controlla i conteggi e le motivazioni prima di interpretare i risultati.

Per la classe g il calcolo usa la media μ, la covarianza campionaria S con divisore n−1 e la probabilità a priori π. Il punteggio è log(π) − ½ [log det(S) + (x−μ)ᵀ S⁻¹ (x−μ)]. Il programma usa una fattorizzazione QR e risolve sistemi triangolari. Sottrae il massimo prima di esponenziare e normalizza per ottenere le probabilità. Tra punteggi entro 10⁻¹² dal massimo prevale la prima classe in ordine di comparsa fra le righe valide.

Le probabilità a priori empiriche sono le frequenze nel campione di addestramento. Quelle uniformi assegnano lo stesso peso alle classi. Nella validazione opzionale con 2–10 gruppi il calcolo esclude un gruppo alla volta e ristima tutti i parametri sui restanti. Le previsioni esterne usano sempre il modello completo. Associa ogni predittore a una colonna diversa del secondo foglio.

Con due predittori puoi collegare il grafico delle regioni di decisione. Lo sfondo mostra le previsioni del modello completo su una griglia di 161 × 161 punti, nelle unità del foglio. I simboli pieni indicano le classi osservate, quelli vuoti le previsioni per i nuovi casi. Vicino a un confine consulta le probabilità nella tabella. Con più di due predittori restano disponibili tutti i risultati numerici.
