# Test di Lepage

**Analizza → Confronti fra gruppi → Test di Lepage**, accanto a Brunner–Munzel. Due campioni, come due colonne di misura oppure come risposta e gruppo. Non c’è un grafico.

L’ipotesi nulla è che i due campioni siano scambiabili. Il valore p congiunto riguarda distribuzioni che differiscono per posizione, dispersione o entrambe. La componente di posizione è il rango e quella di dispersione il punteggio di Ansari–Bradley. I segni sono diagnostici e non hanno valori p separati. Scambiare i campioni lascia invariati L e p e inverte entrambi i segni. Se una varianza dei punteggi è nulla, L e p restano vuoti.

L’esatto tiene fissa la numerosità del primo campione e include le assegnazioni uguali alla statistica osservata. Se le assegnazioni superano 200.000, Trama lascia vuoti il conteggio e il valore p e spiega il motivo. Monte Carlo riporta (estreme + 1) / (repliche + 1), salva il seme e mostra l’errore standard di quella stima. Rifiuta l’estrazione se repliche per N superano 50.000.000. L’annullamento non restituisce un risultato parziale.

Il progetto di esempio è [examples/Lepage.alab](examples/Lepage.alab). Le schermate fuori schermo sono in [examples/lepage](examples/lepage).
