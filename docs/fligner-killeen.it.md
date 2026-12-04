# Controllo di Fligner–Killeen

**Analizza → Confronti fra gruppi → ANOVA a una via → Diagnostica/Assunzioni.** La casella sta accanto a Brown–Forsythe e Bartlett ed è spenta per un’analisi nuova e per una ricetta salvata prima di questa versione. È disponibile solo con il metodo Ordinaria. Welch conserva una scelta precedente e non esegue il controllo. Non c’è un grafico e l’adattamento dell’ANOVA non cambia.

L’ipotesi riguarda la dispersione fra i gruppi, non le loro medie. Ogni gruppo è centrato sulla propria mediana. Le deviazioni assolute sono ordinate, trasformate in punteggi normali e confrontate con un chi-quadro su k − 1 gradi di libertà. df2 resta vuoto. Un gruppo con meno di due osservazioni complete, o punteggi senza varianza, lascia vuoti il chi-quadro, i gradi di libertà e p e indica il motivo. Un gruppo costante con almeno due osservazioni resta utilizzabile se i punteggi nel complesso variano. La decisione usa l’alfa già presente nella pagina. Attivare il controllo non passa il metodo a Welch.

Il progetto di esempio è [examples/Fligner-Killeen.alab](examples/Fligner-Killeen.alab). Le schermate fuori schermo sono in [examples/fligner-killeen](examples/fligner-killeen).
