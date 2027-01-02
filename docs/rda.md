# Analisi discriminante regolarizzata

**Analizza → Analisi discriminante regolarizzata…** assegna ogni osservazione a una delle classi note con un modello intermedio fra quello [lineare](lda.md), che stima una sola covarianza per tutte le classi, e quello [quadratico](qda.md), che ne stima una per classe. Serve quando le classi hanno dispersioni diverse ma poche righe, oppure quando i predittori sono così legati fra loro che la quadratica non si può stimare.

Due parametri fra 0 e 1 regolano la covarianza di ogni classe. Nella finestra puoi scrivere i decimali con la virgola o con il punto.

- **Condivisione della covarianza a**: con 0 ogni classe tiene la propria covarianza, con 1 tutte usano quella comune.
- **Contrazione sferica b**: con 0 non aggiunge nulla, con 1 ogni classe ha la stessa varianza in tutte le direzioni e nessuna covarianza fra i predittori.

Con a = 0 e b = 0 ottieni l’analisi quadratica, con a = 1 e b = 0 la lineare.

## Prova con il progetto di esempio

1. Apri [Discriminante regolarizzata](examples/Discriminante-regolarizzata.alab). Classe contiene le classi, X e Y sono i predittori, Fold divide le righe in tre gruppi e ID dà un nome a ogni riga. Il foglio stima contiene due analisi con gli stessi dati.
2. La prima usa a = 0,5 e b = 0,1, i valori proposti dalla finestra. La log-loss fuori fold è circa 0,3213 e l’accuratezza fuori fold è 19 righe su 24.
3. La seconda ha **Scelta automatica** attiva. In **Combinazioni confrontate** trovi le 12 coppie provate. La log-loss più bassa, circa 0,3068, è quella di a = 0 e b = 0,5. Il grafico collegato mostra tutte le coppie e segna con una stella quella scelta.
4. Guarda E07 nei **Nuovi casi** della prima analisi: il modello sceglie Zeta con probabilità 0,561. In **Opzioni** passa alle probabilità a priori **Uniformi** e ripeti il calcolo. La previsione diventa `B $`, di pochissimo (0,501 contro 0,499). E08 resta senza previsione perché manca AltX, e la riga lo dice.

## Scegliere a e b

La scelta automatica sta nella pagina **Validazione** e richiede una colonna dei fold. Prova a = 0; 0,5; 1 con b = 0; 0,1; 0,5; 1. Per ogni coppia esclude un fold alla volta, ristima medie, covarianze e probabilità a priori sugli altri e calcola la log-loss delle righe escluse: la media di −log della probabilità data alla classe osservata. Vince la coppia con la media più bassa. Se due coppie distano meno di 10⁻¹² vince la prima nell’ordine della tabella. Il modello finale è poi stimato su tutte le righe.

Una coppia che non si può stimare anche in un solo fold è esclusa, con il motivo nella tabella. Se non ne resta nessuna, Trama riporta la tabella con i motivi e non stima alcun modello. I nuovi casi non entrano mai nella scelta.

La log-loss della coppia scelta è stata usata per sceglierla, perciò è un po’ ottimistica. Lo stesso vale per accuratezza e matrice fuori fold della stessa analisi. Per stimare l’errore su dati nuovi servono righe di classe nota tenute da parte prima della scelta.

## Come leggere i risultati

Scegli da 2 a 32 predittori numerici e da 2 a 20 classi. Ogni classe deve avere almeno due righe utilizzabili, anche nei campioni che restano quando un fold è escluso.

I predittori restano nelle unità del foglio. La contrazione sferica aggiunge la stessa varianza a tutti, quindi dipende dalle unità: se un predittore è in millimetri e un altro in chilometri, b agisce soprattutto sul secondo. Con b maggiore di 0 conviene usare colonne con scale confrontabili, per esempio già standardizzate.

Se una covarianza non è definita positiva Trama indica la classe, il fold e, quando lo riconosce, il predittore che dipende dagli altri. Non corregge la matrice di nascosto. Aumenta a o b, oppure togli un predittore.

Per la classe g, con N righe, G classi e p predittori:

- Sₚ = Σ (n_g − 1) S_g / (N − G) è la covarianza comune;
- M_g = (1 − a) S_g + a Sₚ;
- C_g = (1 − b) M_g + b tr(M_g)/p I è la matrice in **Matrici di covarianza effettive**;
- il punteggio è log π_g − ½ [log det C_g + (x − μ_g)ᵀ C_g⁻¹ (x − μ_g)].

Il calcolo usa fattorizzazioni QR e sistemi triangolari, senza invertire matrici. Le probabilità e la log-loss vengono dalle differenze fra i punteggi e non sono mai tagliate. Una riga con probabilità quasi nulla per la propria classe pesa quindi per intero. Fra punteggi entro 10⁻¹² dal massimo vince la prima classe in ordine di comparsa.
