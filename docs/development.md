# Sviluppo e verifiche

[Presentazione](../README.md) · [Archivio delle funzionalità](release-history.md)

Trama usa Python, PySide6/Qt e librerie scientifiche open source. La distribuzione Windows include il runtime; per sviluppare dal sorgente serve invece un ambiente Python compatibile con le dipendenze fissate.

## Piano per la 0.152 e la 0.153

La 0.152 è dedicata esclusivamente alla correzione di bug, alla stabilità e alle prestazioni di Classica Qt. Per ogni correzione riprodurre il problema sulla 0.151 e aggiungere un test di regressione. Per le ottimizzazioni confrontare tempi, memoria e risultati sugli stessi dati, preservando la precisione numerica. Verificare anche la riapertura dei progetti e il funzionamento su Windows al 100% e al 150% nativi.

Le nuove funzionalità riprendono con la 0.153.

### Salvataggio e riapertura al limite di fogli Info

Eseguire `python -m tests.bench_qt_info_project` per misurare tre cicli di salvataggio e riapertura in una cartella temporanea. La prima tabella ha 50.000 righe e sei misure. Le altre 249 hanno quattro righe ciascuna. Ogni tabella ha un foglio Info e una nota flottante. Per una verifica rapida usare `--rows 1000`.

La prova verifica che, raggiunto il limite di 500 fogli Info e note, l'aggiunta di una tabella con foglio automatico fallisca senza modificare il progetto. Cambia una costante locale e confronta i risultati delle formule in due tabelle, i dati mancanti, lo zero negativo e i metadati delle note. Confrontare sulla stessa macchina le mediane in secondi. I tempi riguardano il modello di progetto di Classica Qt ed escludono il disegno delle finestre.

Con il codice applicativo di `9029f279` e 50.000 righe, nella VM Windows 11 il salvataggio ha richiesto 0,461 s e la riapertura 0,930 s. Su Linux le mediane sono state 0,428 s e 1,032 s. Tutti e sei i salvataggi hanno prodotto file da 6.266.896 byte. Sono misure di riferimento per i prossimi interventi.

### Misurare la paginazione delle tabelle

Per riprodurre le attese nella preparazione dell’anteprima di stampa, eseguire `python -m tests.bench_qt_print_pagination --rows 5000` e poi ripetere con `--rows 50000` in un processo nuovo. La seconda prova può occupare più di 1 GiB. Il banco usa dati sintetici e non invia nulla alla stampante. `--mode pages` (predefinito) misura la paginazione in una sola chiamata, come prima della finestra Stampa; `--mode preview` apre la vera Anteprima di stampa e misura il primo evento, l’attesa più lunga fra due eventi, la prima pagina disegnata e l’ultima pagina resa; `--mode pdf` produce il PDF completo e ne registra le impronte del testo e dei pixel per pagina. Eseguire ogni modo in un processo nuovo.

Confrontare sulla stessa macchina la durata della paginazione, il tempo prima che Qt elabori il primo evento e la variazione della memoria residente. Quest’ultima non misura il picco. Verificare anche il numero di pagine e l’impronta SHA-256 del contenuto HTML. A parità di contenuto controllare comunque l’aspetto del PDF, le intestazioni, i colori e le cifre ai cambi di pagina.

## Ambiente di sviluppo

Su Windows con Python 3.13:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m trama_qt
```

Per i test GUI headless configura un display di almeno **1024×768**; una risoluzione inferiore non è un collaudo valido della disposizione dei dialoghi. Per eseguire i test di Classica Qt con il backend nativo su Windows, imposta `$env:QT_QPA_PLATFORM = "windows"` in una sessione PowerShell dedicata. Per verificare la scala del desktop misura i DPI della finestra durante lo smoke interattivo.

Le convenzioni dell'interfaccia Classica (precisione mostrata, token di colore, avvisi, dialoghi, tastiera) sono in [AGENTS.md](../AGENTS.md).

## Verifiche

```sh
python -m unittest discover -s tests -p 'test_qt_*.py'
python tests/legacy_reference.py
python -m trama_qt --smoke CARTELLA
```

Il confronto con campioni esterni richiede i relativi file: la loro assenza non vale come confronto superato. Le fixture sintetiche incluse e le prove di regressione non certificano l'equivalenza universale con un altro programma.

Per uno smoke isolato usa una directory di preferenze dedicata (`APPDATA` su Windows, `HOME` su Linux) e una cartella `MPLCONFIGDIR` separata. Le prove non devono alterare progetti o configurazioni dell'utente.

### Incolla speciale con costanti e note

Dal portabile estratto, in una sessione Windows interattiva, esegui il primo comando al 100% e il secondo al 150% nativo. Verifica i DPI delle finestre con `GetDpiForWindow` e ripristina la scala iniziale alla fine.

```powershell
.\Trama.exe --smoke C:\Transfer\Info96 --only qt-text-info --theme light --size 1600x1000
.\Trama.exe --smoke C:\Transfer\Info144 --only qt-text-info --theme dark --size 1024x768
```

In ciascuna cartella controlla `status.txt`, `report.txt` e i due progetti `*-text-info.alab`. Lo scenario usa dati fissi per la scelta del file e gli appunti. In italiano e inglese verifica Tab, F1 e Invio con eventi Qt, il filtro delle righe, Annulla e Ripeti. Alla riapertura Signal deve contenere le righe 11 e 12, 21 e 22. Il foglio Info associato deve conservare il lotto `0018` e le due note su righe separate.

Il CSV di questo scenario contiene cinque record. Il filtro sulla terza colonna delimita il tratto da `start` a `end` ed elimina `skip`. Prima di incollare devono restare due colonne e due righe, con il valore `*4,5` escluso. Controlla la cattura `row-conditions` in entrambe le lingue.

## Pacchetti Windows

Per produrre l’installer serve [Inno Setup](https://jrsoftware.org/isinfo.php), versione 6.3 o successiva. Se il compilatore si trova in una cartella diversa da quelle standard, passa `-Iscc 'C:\percorso\ISCC.exe'` a `build.ps1`.

```powershell
.\build.ps1
```

La build crea lo ZIP portabile, l’installer `Trama-x.y.z-Windows-x64-Setup.exe` e `SHA256SUMS.txt` in `dist`. I due pacchetti contengono la stessa build Qt e le relative licenze. Carica entrambi i pacchetti e le impronte nella release pubblica `vX.Y.Z`. **Aiuto → Controlla aggiornamenti…** legge le release pubbliche e propone il pacchetto adatto all’edizione in uso. Per l’aggiornamento dall’app serve un asset con dimensione e digest SHA-256 nell’API di GitHub.

Prima di distribuire una build verifica test, avvio del portabile estratto, flussi GUI pertinenti, salvataggio e riapertura, export e corrispondenza fra sorgente e archivio. I digest pubblicati servono a controllare l'integrità del download, non sono una certificazione del software.

Per contributi e segnalazioni usa gli strumenti del repository, senza allegare dati riservati, credenziali o documenti di terzi non redistribuibili. Consulta [licenza e diritti](legal.md) e [crediti](../THIRD_PARTY_NOTICES.md).

### Verifica degli esempi nel portabile

Dalla radice del sorgente usato per la build, imposta un profilo di prova isolato ed esegui entrambi i comandi sostituendo il nome dello ZIP con quello prodotto.

```sh
python -m tests.check_portable_examples dist/Trama-x.y.z-Windows-x64.zip
python -m tests.check_portable_examples dist/Trama-x.y.z-Windows-x64.zip --refresh
```

Il primo comando apre copie temporanee dei progetti `.alab` presenti in `Trama/docs/examples/`. Controlla l’ordine dei fogli e delle analisi, i riferimenti, i fogli Info, il numero di layout e i valori delle tabelle con e senza esclusioni. Dopo due salvataggi e riaperture confronta i file byte per byte. Il secondo comando aggiunge il ricalcolo e il disegno dei grafici prima di salvare.

Il verificatore termina con errore se mancano tutti gli esempi o se un progetto fallisce. Confronta il numero degli esempi con quello atteso per la build. La prova usa Python e il modello di progetto di Classica Qt. Verifica separatamente l’eseguibile estratto sul desktop Windows alle due scale native.

## Compatibilità dopo la rinomina

Il prodotto e i nuovi pacchetti si chiamano **Trama**. Il formato `.alab`, i nomi tecnici delle preferenze e il protocollo degli appunti conservano i loro identificatori storici. Il codice Tk è archiviato in `tramastat.py` con i relativi test storici. Le release fino alla 0.70.0 mantengono i nomi originali dei loro archivi ed eseguibili.

