# Tendenza di Cochran–Armitage esatta condizionata

**Analizza → Confronti fra gruppi → Tabella di contingenza**, con il test di tendenza di Cochran–Armitage. Il risultato normale bilaterale storico non cambia se mancano metodo, alternativa, evento e ordine dei livelli. Una ricetta nuova chiede il metodo, l’alternativa e un ordine confermato, e salva l’evento.

I punteggi sono 0, 1, … nell’ordine confermato. La statistica T cresce quando gli eventi si spostano verso i livelli successivi. L’esatto condiziona entrambi i margini e non espande i conteggi in righe. Il confronto bilaterale è l’intero |N·T − K·Σ s·n|. Crescente e decrescente sono le code unilaterali inclusive. Se gli aggiornamenti stimati superano 1.000.000 i valori p di permutazione restano vuoti e T ed E(T) sono comunque riportati. Solo una scelta esplicita di Normale esce da quel limite. Un ordine salvato che non coincide più con le righe non viene riordinato in silenzio.

Il progetto di esempio è [examples/Cochran-Armitage.alab](examples/Cochran-Armitage.alab). Le schermate fuori schermo sono in [examples/cochran-armitage](examples/cochran-armitage).
