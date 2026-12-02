# Titoli dei risultati e dei grafici in Classica Qt

Il progetto di esempio `Profilo-dati-mancanti.alab` contiene una ricetta e un foglio chiamato `dati`. Aprendo il risultato o il grafico, il Navigatore e la pagina mostrano **Profilo dei dati mancanti · dati** in italiano e **Missing data patterns of dati** in inglese. I nomi assegnati dall’utente si conservano anche riaprendo il progetto in un’altra lingua.

Sul sorgente `a77a60a`, il collaudo ha confrontato il testo della pagina con quello della voce selezionata nel Navigatore su Windows 11. Ha aperto risultato e grafico in italiano e inglese a entrambe le scale native, 96 e 144 DPI. Gli 83 test sono passati a ciascuna scala. Su Linux, 177 test coprono finestra principale, profilo dei dati mancanti e traduzioni. Il test di regressione fallisce sul codice precedente già alla prima apertura in italiano.

Nel primo giro a 96 DPI, due esportazioni dello stesso grafico differivano nel nome del ritaglio SVG e nei suoi due riferimenti. Il rettangolo e i dati disegnati coincidevano. I due file raccolti sulla VM, dopo la correzione, hanno la stessa impronta SHA-256, `06d628f76cd156d27517f9101cef18399584e3a1559889ccf39adc68d8a88380`. La prova nell'app esporta due report consecutivi e confronta byte per byte i file di dati e le figure, compresi i layout. L’indice HTML e il manifesto sono esclusi da questo confronto. Il rendering QtSvg a 1000 × 600 pixel dell’originale e del file corretto ha prodotto immagini identiche. Su uno scatter sintetico da 50.000 punti, la normalizzazione di un SVG da 5,1 MiB ha richiesto circa 0,08 s in una prova Linux. Altri 35 test su Linux coprono il report e la sua esportazione.

Ho verificato anche le due analisi consegnate sul candidato. Nel caso del profilo su otto righe, due sono complete, cinque sono parziali e una è interamente mancante. Per la kappa di Fleiss i giudizi individuali e i conteggi danno entrambi 0,3298429319371728. Nei 38 test mirati sono compresi il confronto con statsmodels e la copia del risultato dalla griglia Qt.

[Schermata del risultato in italiano, Windows al 150%](../media/qt-generated-analysis-title-it.png)
