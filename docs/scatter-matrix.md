# Matrice di dispersione

In **Analizza → Matrice di correlazione**, seleziona da due a otto variabili e scegli **Matrice di dispersione** nel campo **Grafico**. In `Filtri-e-dispersione.alab` trovi un esempio con Tempo, Segnale e Temperatura.

In diagonale leggi l’istogramma di ogni variabile. Sotto la diagonale ogni punto rappresenta una coppia di misure, nelle unità originali anche con Spearman. Sopra la diagonale trovi il coefficiente con segno e il numero di coppie valide. La scelta dei dati mancanti vale sia per i grafici sia per i coefficienti.

Fai clic su un pannello sotto la diagonale oppure scegli la coppia e attiva **Ingrandisci pannello…**. Puoi passare alla coppia successiva senza ripetere l’analisi. Per serie grandi il grafico mostra fino a 2.500 punti per pannello e 10.000 nell’ingrandimento. Coefficiente e numerosità usano tutte le coppie valide.

Nel pannello ingrandito attiva **Seleziona area**, poi trascina un rettangolo oppure compila i quattro limiti e premi Invio. I limiti includono i punti sul bordo. L'elenco comprende tutte le osservazioni valide nell'area, anche quelle non disegnate nel campione a schermo. Seleziona un'osservazione e usa **Vai al foglio** per ritrovarla nei dati. Se un filtro di vista la nasconde, Trama lo indica. La selezione vale per la sessione e le evidenze grafiche restano a schermo. Prova il flusso aprendo [Selezione-area-matrice-dispersione.alab](examples/Selezione-area-matrice-dispersione.alab).

# Scatter matrix

In **Analyze → Correlation matrix**, select two to eight variables and choose **Scatter matrix** under **Graph**. Open `Filtri-e-dispersione.alab` for an example using Tempo, Segnale and Temperatura.

The diagonal shows each variable’s histogram. Below it, points show paired observations in their original units, including for Spearman. Above it, each panel shows the signed coefficient and count of valid pairs. Your missing-data setting applies to both the plots and coefficients.

Click a panel below the diagonal, or select a variable pair and activate **Zoom panel…**. Step through pairs without refitting. Large datasets show up to 2,500 points per panel and 10,000 in the enlarged view. The coefficient and sample count use every valid pair.

In the enlarged panel, turn on **Select area**, then drag a rectangle or enter the four bounds and press Enter. Points on the boundary are included. The list includes every valid observation in the area, including observations outside the displayed sample. Choose an observation and use **Go to sheet** to find its row. Trama tells you when a view filter hides the row. The selection lasts for the session and its highlights appear on screen only. Try the workflow with [Selezione-area-matrice-dispersione.alab](examples/Selezione-area-matrice-dispersione.alab).
