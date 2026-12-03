# Fogli Info · importazione e riapertura

Commit dell'applicazione `e95a93b20658462f4a14da143953c6dc2cceeb96`.

L'apertura in Trama, il salvataggio in un nuovo progetto ALAB e una seconda apertura danno gli stessi risultati su Windows e Linux per 72 file di riferimento. I file di partenza conservano la propria impronta SHA-256.

| Contenuto dei progetti | File | Verifica |
| --- | ---: | --- |
| XML con fogli Info | 38 | Titoli, ordine dei fogli, nomi e valori di ogni campo e testo delle note |
| Binari con fogli Info | 18 | Stessi confronti sul contenuto dei record binari |
| Archivi ZIP con fogli Info | 6 | Stessi confronti sugli oggetti dei fogli archiviati |
| Progetti privi di fogli Info | 10 | Il progetto importato e la copia ALAB riaperta hanno zero fogli Info |

I 62 file con contenuto comprendono **67 fogli, 428 coppie nome/valore e due note testuali non vuote**. I valori attesi sono stati letti nei dati di origine con un lettore di verifica indipendente dal modulo d'importazione. Gli identificatori assegnati da Trama restano stabili al salvataggio e alla riapertura. La compatibilità degli stili di note di origine resta da verificare con esempi che contengano la relativa formattazione.

In Classica Qt, all'apertura di un progetto con soli fogli Info si vede il primo foglio. Per un archivio che salva il foglio Info attivo, Trama usa quello. Se una nota di un foglio Info è illeggibile o supera il limite, l'importazione conserva titolo e campi validi e indica nella barra di stato la nota omessa. Si può salvare il contenuto recuperato in un nuovo progetto ALAB.

## Importazione di note da testo

In Vetro e Classica il test riproduce la perdita di una modifica ancora in corso quando il file di testo supera lo spazio disponibile. Sul commit indicato entrambi gli editor rifiutano il testo prima di modificare il documento. I test Qt controllano anche la cronologia di Annulla e la formattazione esistente.

Con Vetro, uno smoke aggiuntivo su Windows ha esercitato il pulsante **Importa note…** e un file UTF-8 con BOM, terminazioni CRLF e testo Unicode. Il controllo usa widget reali con il plugin Qt `windows` e fornisce al selettore il nome di un file di prova. Sono stati verificati il rifiuto a 262.145 caratteri complessivi, l'importazione al limite di 262.144, un file vuoto al limite e due Annulla distinti per l'importazione e la modifica digitata. La nota di origine mantiene il grassetto.

Su Windows sono passati i 15 test mirati e l'intero modulo della finestra Qt (63 test, con sovrapposizione tra i gruppi). Su Linux sono passati i 15 test mirati. Queste prove riguardano il codice sorgente.

## Impronte dei report

| Rapporto | SHA-256 |
| --- | --- |
| Confronto degli originali · Windows | `15ac33c58e04346e8929dfa2d6490c46e4d912ba47c687ea914ed07735724dc2` |
| Confronto degli originali · Linux | `01a8014a3b2f07f4828a4923b8d845c561a2df1168c51222f0997e5c50621704` |
| Progetti senza fogli Info · Windows | `450213ae89790b71fa31a36e5979a13a7d70910210d5dc745047359c7fcc9701` |
| Progetti senza fogli Info · Linux | `68fbdd37838a5b893e339ede09333343214763d2648d5ddd2c0593f4865e06d2` |
| Widget nativo Windows · importazione al limite | `485d10ae530cc842d760a92db9faf13e0ff452a529fc8077002f7278d5ae1e6c` |

## Formattazione delle note negli archivi ZIP

I fogli Info e le note delle tabelle importano grassetto, corsivo e sottolineato anche quando uno stile riguarda un solo carattere. Gli indici si riferiscono ai caratteri Unicode. Un carattere supplementare, come 🧪, occupa una sola posizione nel progetto, anche quando Qt usa due unità per rappresentarlo. I separatori di paragrafo vengono salvati come a capo ALAB.

Il caso di riferimento è una nota di tre righe salvata su Windows. La prima riga ha il grassetto e termina con 🧪, la seconda ha il corsivo e contiene accenti e µ, la terza è sottolineata. Dopo l’importazione, i tre intervalli attesi sono `[0, 7)`, `[8, 16)` e `[17, 22)`. Se gli intervalli sono fuori dal testo o si sovrappongono, il recupero conserva il testo della nota. Le impostazioni di tipografia diverse dai tre stili non rientrano in questa verifica.

## Formattazione nei file binari

I file binari PZF e PZT nel profilo PCFFGRA4 possono salvare lo stile in record separati dal testo. Trama importa grassetto, corsivo e sottolineatura anche in combinazione sullo stesso carattere. I ritorni a capo mantengono il proprio stile quando fanno parte di un intervallo formattato.

Sette campioni PZF salvati su Windows contengono lo stesso testo con lettere accentate, µ e tre righe. Coprono testo semplice, ciascuno dei tre stili, stili combinati, formattazione uniforme e un intervallo tra due righe. I record con conteggi incompatibili, intervalli fuori testo o stili duplicati lasciano disponibile il testo semplice. Il controllo non riguarda font, dimensioni o colori.

## Scrivere testo formattato nelle note

Con il cursore nelle note, **Ctrl+B**, **Ctrl+I** e **Ctrl+U** attivano o disattivano grassetto, corsivo e sottolineato per i caratteri successivi. La barra **Testo** offre gli stessi tre comandi. Se si seleziona un passaggio, il comando si applica al testo selezionato. Il passaggio alla tabella delle costanti disattiva questi pulsanti.

Sul commit `3c15066` il collaudo ha confrontato il progetto importato con una nota riscritta in Classica Qt. La sequenza comprende testo normale, grassetto, grassetto e corsivo insieme, solo corsivo, sottolineato e ritorno al normale. I quattro intervalli corrispondono anche dopo il salvataggio e la riapertura in ALAB. La prova è stata eseguita sul desktop Windows 11 a 96 e 144 DPI, con tastiera e clic sulla barra, in italiano e inglese.

[Schermata della selezione con stili misti, Windows al 150%](../media/info-note-emphasis-it.png)

## Carattere e dimensione delle note

Con il cursore nelle note di un foglio Info, i comandi **Carattere** e **Dimensione** della barra **Testo** agiscono sulla selezione o sul testo che si scriverà. La modifica si può annullare in un passo. Il progetto ALAB conserva famiglia e dimensione per ogni passaggio. I lettori precedenti recuperano testo e stili di enfasi.

I fogli Info in formato binario compatibile importano anche la famiglia del carattere e la dimensione in punti quando i record le identificano. Nella verifica, le note dei sette campioni PZF conservano Arial a 12 punti insieme agli stili di origine. Nel foglio riaperto e nel PDF una prima riga modificata a 24,5 punti mantiene quella dimensione, mentre le righe successive conservano 12 punti.

Negli archivi ZIP vengono letti carattere e dimensione dagli attributi di ogni intervallo. Lo stesso vale per le note fluttuanti sulle tabelle, sui risultati e sui grafici quando il formato d’origine contiene i dati. Il comando **Carattere** nella finestra della nota modifica il passaggio selezionato con gli stessi controlli dei fogli Info. La nota resta associata al proprio foglio anche dopo la riapertura di ALAB.

Su quattro progetti di riferimento, la stessa nota ha ripreso Verdana a 9 punti dal PZF e dal suo archivio ZIP. Due altri PZF hanno conservato Arial a 12 punti. Un esempio sintetico con più stili verifica che il cambio di dimensione su un passaggio lasci intatti gli altri.

## Allineamento dei paragrafi

Con il cursore nelle note di un foglio Info, i pulsanti di allineamento della barra **Testo** agiscono sul paragrafo corrente o sui paragrafi selezionati. Il menu contestuale delle note offre anche **Giustificato**. Un solo **Annulla** ripristina gli allineamenti precedenti della selezione.

Il progetto ALAB e la stampa in PDF conservano l’allineamento e la formattazione del testo. I fogli Info dei progetti ZIP e dei PZF binari compatibili recuperano gli allineamenti salvati. Un campione con tre paragrafi verifica centro, giustificato e destra. Un secondo campione binario verifica due paragrafi allineati a destra, il ritorno a sinistra con una riga vuota e un ultimo paragrafo centrato.

Quando **Duplica famiglia** crea una copia locale dell’unico foglio Info di progetto, la copia conserva caratteri, colori, collegamenti, allineamenti e l’impostazione delle costanti.

## Larghezza delle costanti e delle note

In Classica Qt si può trascinare il divisore fra costanti e note oppure il bordo destro di ciascuna intestazione della tabella. Allargando una colonna, l’altra conserva la larghezza scelta. Quando le due superano lo spazio disponibile, compare lo scorrimento orizzontale. In un pannello stretto i pulsanti vanno a capo.

La vista è salvata per foglio in ALAB. Quando un archivio di origine contiene le proporzioni della tabella e dei pannelli, l’importazione le ripristina. Sul commit `8fa1020` sono stati aperti due archivi, ridimensionati colonna e divisore e riaperta la copia ALAB sul desktop Windows 11 a 96 e 144 DPI. Le larghezze prima e dopo la riapertura coincidono in italiano e in inglese.

[Schermata del foglio riaperto su Windows al 150%](../media/info-column-widths-it.png)

## Copia e incolla delle costanti

Nel foglio Info di Classica Qt, Maiusc con i tasti freccia estende la selezione a più righe e colonne. Copia separa nome e valore con un tabulatore. Incolla conserva accenti, virgole decimali e zeri iniziali. Annulla ripristina in un passo tutte le costanti modificate dall’incolla. Se il blocco supera la larghezza o il numero di righe disponibili, il foglio conserva i valori precedenti.

Sul commit `7f1bde7`, il collaudo dal sorgente su Windows 11 ha copiato due righe, incollato i nuovi valori, annullato e ripetuto la modifica, quindi salvato e riaperto il progetto. I valori `0013` ed `Été` sono stati riletti dalla copia ALAB in italiano e inglese, al 100% e al 150% nativi. A ciascuna scala sono passati 35 test sui fogli Info.

[Selezione di quattro celle su Windows al 150%](../media/info-clipboard-it.png)

**Canc** svuota le costanti selezionate lasciando al loro posto righe e colonne. **Annulla** recupera tutti i valori in un passo. Nelle note si può selezionare un passaggio e usare **Taglia** dalla barra oppure **Ctrl+X**. Con il cursore nella tabella delle costanti, Ctrl+X conserva i valori e il contenuto degli appunti.

Sul commit `ad809d6` il test di regressione copre la selezione rettangolare che Qt suddivide internamente in più intervalli. Sul desktop Windows 11 sono passati 37 test a 96 DPI e gli stessi 37 a 144 DPI. Le prove in italiano e inglese hanno verificato Canc, il comando di cancellazione dalla barra, Taglia nelle note, Annulla e la riapertura del file ALAB.

## Selezione delle costanti alla riapertura

Il foglio Info conserva il rettangolo selezionato al salvataggio. Si può riaprire il progetto e premere subito **Ctrl+C** per copiare le stesse celle, oppure **Maiusc+Freccia giù** per estendere la selezione. Spostare la selezione da sola non rende il progetto modificato. Il comando **Salva** registra la nuova posizione anche in questo caso.

Sul commit `05067dd` sono stati aperti due progetti con le stesse costanti. Uno ha restituito nomi e valori di due righe, l'altro soltanto i valori `2,5` e `Nord`. Dopo la conversione in ALAB, le prove hanno verificato la copia immediata, l'estensione alla riga vuota e la riapertura con la sola cella `Site` selezionata. Su Windows 11 sono passati 40 test al 100% e gli stessi 40 al 150% nativi, con prove in italiano e inglese. Il lettore della 0.121.0 ha recuperato costanti e note dai quattro ALAB salvati durante il collaudo.

[Colonna dei valori selezionata alla riapertura su Windows al 150%](../media/info-selection-it.png)

## Data dell’esperimento

In Classica Qt, un clic sul valore della data apre l’editor. La freccia a destra apre il calendario. La data segue il formato breve di Windows. Si può cambiare il giorno anche da tastiera e annullare la modifica. Se si incolla un blocco partendo dal nome della data, la prima riga incollata finisce subito sotto, tra le costanti.

All’importazione di un archivio con una data esplicita, il foglio usa quel giorno anche quando il testo della prima costante è diverso. Il nome della costante resta quello scelto nel progetto. Se manca una data valida, Trama conserva il testo disponibile.

Sul candidato `51bfadf` il progetto di prova conteneva il 29 febbraio 2024 e la scritta `009`. Su Windows 11 il calendario si è aperto sul 29 febbraio. Dopo aver scelto il 28, Annulla e Ripeti hanno ripristinato i due giorni. Un successivo salvataggio con l’editor ancora aperto ha conservato il 1° marzo alla riapertura. La prova è passata in italiano e inglese, al 100% e al 150% nativi.

[Calendario del foglio Info su Windows](../media/info-calendar-it.png)
