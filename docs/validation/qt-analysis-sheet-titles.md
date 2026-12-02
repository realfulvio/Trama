# Titoli dei risultati e dei grafici in Classica Qt

Il progetto di esempio `Profilo-dati-mancanti.alab` contiene una ricetta e un foglio chiamato `dati`. Aprendo il risultato o il grafico, il Navigatore e la pagina mostrano **Profilo dei dati mancanti · dati** in italiano e **Missing data patterns of dati** in inglese. I nomi assegnati dall’utente si conservano anche riaprendo il progetto in un’altra lingua.

Sul sorgente `a77a60a`, il collaudo ha confrontato il testo della pagina con quello della voce selezionata nel Navigatore su Windows 11. Ha aperto risultato e grafico in italiano e inglese a entrambe le scale native, 96 e 144 DPI. Gli 83 test sono passati a ciascuna scala. Su Linux, 177 test coprono finestra principale, profilo dei dati mancanti e traduzioni. Il test di regressione fallisce sul codice precedente già alla prima apertura in italiano.

Nel primo giro a 96 DPI, due esportazioni dello stesso grafico differivano nel nome del ritaglio SVG e nei suoi due riferimenti. Il rettangolo e i dati disegnati coincidevano. I due file raccolti sulla VM, dopo la correzione, hanno la stessa impronta SHA-256, `06d628f76cd156d27517f9101cef18399584e3a1559889ccf39adc68d8a88380`. La prova nell'app esporta due report consecutivi e confronta byte per byte i file di dati e le figure, compresi i layout. L’indice HTML e il manifesto sono esclusi da questo confronto. Il rendering QtSvg a 1000 × 600 pixel dell’originale e del file corretto ha prodotto immagini identiche. Su uno scatter sintetico da 50.000 punti, la normalizzazione di un SVG da 5,1 MiB ha richiesto circa 0,08 s in una prova Linux. Altri 35 test su Linux coprono il report e la sua esportazione.

Ho verificato anche le due analisi consegnate sul candidato. Nel caso del profilo su otto righe, due sono complete, cinque sono parziali e una è interamente mancante. Per la kappa di Fleiss i giudizi individuali e i conteggi danno entrambi 0,3298429319371728. Nei 38 test mirati sono compresi il confronto con statsmodels e la copia del risultato dalla griglia Qt.

[Schermata del risultato in italiano, Windows al 150%](../media/qt-generated-analysis-title-it.png)

## Rinomina dal Navigatore

Nel Navigatore, **Rinomina foglio** permette di dare nomi distinti al risultato e al grafico della stessa analisi. Con **Ctrl+Z** si ripristina il nome precedente, anche quando è generato nella lingua corrente. **Ctrl+Y** riapplica la rinomina. La pagina e il risultato calcolato restano aperti durante entrambe le operazioni.

Nel collaudo del sorgente `60f0395`, il dialogo di rinomina ha ricevuto il nuovo nome e la conferma con Invio. Il Navigatore ha ricevuto Ctrl+Z e Ctrl+Y per il risultato e per il grafico. Le quattro sessioni hanno coperto entrambe le lingue su Windows 11 al 100% e al 150% nativi. Sono passati 23 test per ciascuna scala e 40 test mirati su Linux. Nella verifica estesa della rinomina su Linux sono passati 196 test. Le prove includono il caso in cui, dopo la rinomina, si elimina un foglio e cambia la posizione degli altri.

Nel dialogo per applicare uno stile a più figure, la verifica ridimensiona la finestra e confronta l’immagine con il massimo rettangolo che entra nell’anteprima alle proporzioni del grafico. Durante il collaudo a 144 DPI, per un grafico da 9,72 × 2,91 pollici, un riquadro di 407 × 202 pixel logici ha mostrato un’immagine di circa 407 × 121 pixel logici.

[Risultato rinominato in italiano, Windows al 150%](../media/qt-renamed-result-it.png)

## Rinominare dalla barra inferiore

Fai clic sul nome del foglio nella barra inferiore, modifica il testo e premi **Invio**. Puoi confermare anche passando al Navigatore. La freccia accanto al nome apre l’elenco dei fogli. Risultato e grafico possono avere titoli diversi e conservarli alla riapertura del progetto.

Sul sorgente `25d55a4` la prova ha rinominato sia il risultato sia il grafico dalla barra, annullato e ripetuto entrambe le modifiche con la tastiera, cambiato foglio dalla freccia e riletto i titoli dal file ALAB salvato. Il percorso è passato in italiano e inglese sul desktop di Windows 11 a 96 e 144 DPI nativi. Sono passati 31 test per ciascuna scala e 49 test mirati su Linux. Un controllo grafico verifica che il testo originario scompaia durante la digitazione.

[Modifica del nome nella barra inferiore, Windows al 150%](../media/qt-sheet-picker-edit-it.png)

## Scegliere un foglio nella sezione attiva

Sul sorgente `8be69aa`, la verifica ha creato due tabelle dati, due risultati, due grafici e un foglio Info. Dalla freccia accanto al nome del grafico ha scelto il secondo grafico, è passata a Info e ha riaperto Grafici con la tastiera. Il secondo grafico era ancora selezionato. Il passaggio ai dati ha aperto la sua tabella sorgente. Gli elenchi hanno mostrato rispettivamente due tabelle, due grafici, un foglio Info e due risultati.

La prova è passata in italiano con tema chiaro e in inglese con tema scuro sulla VM Windows 11 al 100% e al 150% nativi. A ogni scala sono passati anche 38 test su titoli, comandi dei fogli e scorciatoie. Fra questi, da una tabella priva di risultati e layout, Ctrl+Alt+R e Ctrl+Alt+L hanno aperto i rispettivi dialoghi e Esc ha riportato alla stessa tabella. La VM è tornata alla risoluzione e alla scala iniziali.

[Elenco dei due grafici, Windows al 150%](../media/qt-section-picker-it-144dpi.png)

## Sezioni Risultati e Layout vuote

Sul sorgente `34c88dc`, il clic sui pulsanti Risultati e Layout ha aperto le sezioni vuote e ha lasciato visibili la barra degli strumenti e il Navigatore. Dalla tabella dati, Ctrl+Alt+R e Ctrl+Alt+L hanno invece aperto i dialoghi per creare un’analisi o un layout. Esc ha riportato alla seconda tabella del progetto, quella da cui era partito il comando. Cambiando scheda di progetto e tornando alla prima si è ritrovata la sezione Layout vuota.

La verifica è passata sul desktop Windows 11 a 96 e 144 DPI nativi, in italiano con tema chiaro e in inglese con tema scuro. A entrambe le scale sono passati anche i 40 test sui comandi dei fogli, le scorciatoie e i titoli. A fine prova il desktop è tornato alla configurazione iniziale.

[Sezione Risultati senza fogli, Windows al 150%](../media/qt-empty-results-it-144dpi.png)

## Ordine dei fogli e modifiche in corso

Sul sorgente `f475706` la barra ha aperto il foglio Info successivo alla seconda tabella dati. Ctrl+PagGiù si è fermato sulla seconda tabella, l’ultima della sezione Dati, mentre Alt+Sinistra ha riaperto il foglio lasciato in precedenza. Le prove sono partite da visite in ordine diverso dalla posizione dei fogli nel progetto.

Nel foglio sorgente di una regressione, il test ha digitato 10 al posto di 2 nel primo valore di Y e ha premuto Ctrl+PagGiù direttamente nell’editor. Al termine del ricalcolo si è aperta la seconda tabella. Il nuovo valore era presente nel file ALAB e la pendenza era passata da 2 a −2. I quattro progetti salvati durante il collaudo, riaperti e ricalcolati separatamente, hanno restituito la stessa pendenza.

Su Windows 11 il percorso è passato in italiano e inglese a entrambe le scale native (96 e 144 DPI), con 42 test Qt superati per scala. Il collaudo ha usato il sorgente.

## Avviare un’analisi mentre si scrive in una cella

Con X = (1, 2, 3) e Y = (2, 4, 6), la regressione lineare ha pendenza +2. Sul sorgente `6e4b497` il test ha sostituito il primo Y con 10 e premuto Ctrl+Maiusc+A direttamente nella cella. Il dialogo ha letto 10 e la regressione ha restituito −2. Ripetendo il comando dopo aver digitato 14, sia il risultato già collegato sia la nuova regressione hanno dato −4. I quattro progetti ALAB salvati nelle prove hanno restituito entrambe le pendenze di −4 anche al ricalcolo dopo la riapertura.

Il collaudo è passato sul desktop della VM Windows 11 al 100% e al 150% nativi, in italiano con tema chiaro e in inglese con tema scuro. A ogni scala sono passati 55 test sui fogli, le scorciatoie e il profilo dei dati mancanti. Su Linux sono passati 278 test sui comandi dei fogli e sulla finestra di Classica Qt.

### Verifica del portabile e dell’installer

Nel candidato Windows `570fb78` il test ha aperto lo stesso progetto con Trama installata e con il portabile estratto dallo ZIP. Digitando 20 al posto di 12 e premendo Ctrl+Maiusc+A, in tutte e quattro le prove la regressione ha mostrato una pendenza di −2. I progetti salvati contengono le coppie (1, 20), (2, 14), (3, 16) e le colonne X e Y scelte per la regressione.

Entrambe le distribuzioni sono state provate in italiano al 100% e in inglese al 150% nativi. Nella schermata italiana alcune etichette della tabella dei risultati sono ancora in inglese, fra cui «Slope» e «Intercept». I 2.701 file comuni alle due distribuzioni hanno la stessa impronta. La disinstallazione ha conservato il progetto di prova e l’associazione predefinita dei file ALAB.

[Regressione eseguita dalla cella con Trama installata, Windows al 100%](../media/qt-regression-from-active-editor-it.png)

### Etichette dei risultati della regressione

Sul sorgente `385520d`, il foglio italiano mostra «Pendenza», «Intercetta», «Errore standard della pendenza» e i limiti dell’intervallo di confidenza. Sono state verificate anche le intestazioni dei residui, le coordinate della curva, il livello della banda puntuale e le note di estrapolazione. Gli appunti conservano la riga originale `Slope` con valore −2. Nel progetto ALAB del test, le colonne dati chiamate dall’utente «Slope» e «Intercept» mantengono questi nomi e la ricetta riaperta restituisce la stessa pendenza.

La prova è passata su Windows 11 a 96 e 144 DPI nativi in italiano e inglese. A entrambe le scale la prima colonna contiene per intero tutte le etichette del riepilogo. Sono passati 49 test per scala, oltre alle prove di copia e riapertura nelle quattro finestre. Su Linux sono passati 119 test in due gruppi.

[Etichette italiane nel foglio di regressione, Windows al 150%](../media/qt-regression-labels-it-144dpi.png)

### Incertezza dell’intercetta nella regressione lineare

Sul sorgente `e7f9e41`, le quattro nuove righe compaiono dopo le statistiche e le opzioni già presenti nel riepilogo. Su un campione di 13 coppie, R ha restituito un errore standard dell’intercetta pari a 193,71602138413147, un intervallo al 95% da −912,908082937678 a −60,175906260742124 e una deviazione standard residua di 75,8954867325287. Lo scarto assoluto massimo di Trama sui quattro valori è stato 3,5 × 10⁻¹³ per eccesso.

Sulla VM Windows 11 il test ha aperto il riepilogo di un secondo campione in italiano e inglese, alla scala nativa del 100% e del 150%, con una banda impostata al 92,5%. Ha controllato i valori nella tabella, le etichette, la copia della selezione e la riapertura del progetto. I 70 test mirati sono passati su Linux e a ciascuna delle due scale Windows. Al termine Windows è tornato a 96 DPI.

[Riepilogo in italiano al 150% su Windows](../media/qt-linear-intercept-it-144dpi.png)

### Verifica delle distribuzioni Windows

Il candidato privato `e819a2b` comprende il riepilogo aggiornato e la relativa guida. Il test ha avviato entrambi gli eseguibili sul desktop Windows 11 e ha copiato la tabella dei risultati negli appunti.

| Scala nativa | Lingua | Installer | Portabile |
|---|---|---|---|
| 100% (96 DPI) | Italiano | Verificato | Verificato |
| 150% (144 DPI) | Inglese | Verificato | Verificato |

Con le osservazioni (1, 20), (2, 14), (3, 16), tutte e quattro le copie riportano una pendenza di −2, errore standard dell’intercetta 4,9888765157, limiti al 95% da −42,7230197453 a 84,0563530786 e deviazione standard residua 3,2659863237. Per i quattro nuovi valori copiati, lo scarto assoluto rispetto a R è inferiore a 3 × 10⁻⁹. Il progetto salvato contiene i tre valori di Y e la ricetta applicata. I 2.701 file comuni dell’installazione e del portabile coincidono per SHA-256. La disinstallazione ha conservato il progetto di prova e l’associazione predefinita. Il collaudo ha ripristinato la scala del desktop.

[Riepilogo nell’app installata in italiano](../media/qt-linear-intercept-installed-it.png) · [Riepilogo nel portabile in inglese](../media/qt-linear-intercept-portable-en.png)
