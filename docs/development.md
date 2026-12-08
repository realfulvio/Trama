# Sviluppo e verifiche

[Presentazione](../README.md) · [Archivio delle funzionalità](release-history.md)

Trama usa Python, PySide6/Qt e librerie scientifiche open source. La distribuzione Windows include il runtime; per sviluppare dal sorgente serve invece un ambiente Python compatibile con le dipendenze fissate.

## Ambiente di sviluppo

Su Windows con Python 3.13:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m trama_qt
```

Per i test GUI headless configura un display di almeno **1024×768**; una risoluzione inferiore non è un collaudo valido della disposizione dei dialoghi.

Le convenzioni dell'interfaccia Classica (precisione mostrata, token di colore, avvisi, dialoghi, tastiera) sono in [AGENTS.md](../AGENTS.md).

## Verifiche

```sh
python -m unittest discover -s tests -p 'test_qt_*.py'
python tests/legacy_reference.py
python -m trama_qt --smoke CARTELLA
```

Il confronto con campioni esterni richiede i relativi file: la loro assenza non vale come confronto superato. Le fixture sintetiche incluse e le prove di regressione non certificano l'equivalenza universale con un altro programma.

Per uno smoke isolato usa una directory di preferenze dedicata (`APPDATA` su Windows, `HOME` su Linux) e una cartella `MPLCONFIGDIR` separata. Le prove non devono alterare progetti o configurazioni dell'utente.

## Pacchetti Windows

Per produrre l’installer serve [Inno Setup](https://jrsoftware.org/isinfo.php), versione 6.3 o successiva. Se il compilatore si trova in una cartella diversa da quelle standard, passa `-Iscc 'C:\percorso\ISCC.exe'` a `build.ps1`.

```powershell
.\build.ps1
```

La build crea lo ZIP portabile, l’installer `Trama-x.y.z-Windows-x64-Setup.exe` e `SHA256SUMS.txt` in `dist`. I due pacchetti contengono la stessa build Qt e le relative licenze. Carica entrambi i pacchetti e le impronte nella release pubblica `vX.Y.Z`. **Aiuto → Controlla aggiornamenti…** legge le release pubbliche e propone il pacchetto adatto all’edizione in uso. Per l’aggiornamento dall’app serve un asset con dimensione e digest SHA-256 nell’API di GitHub.

Prima di distribuire una build verifica test, avvio del portabile estratto, flussi GUI pertinenti, salvataggio e riapertura, export e corrispondenza fra sorgente e archivio. I digest pubblicati servono a controllare l'integrità del download, non sono una certificazione del software.

Per contributi e segnalazioni usa gli strumenti del repository, senza allegare dati riservati, credenziali o documenti di terzi non redistribuibili. Consulta [licenza e diritti](legal.md) e [crediti](../THIRD_PARTY_NOTICES.md).

## Compatibilità dopo la rinomina

Il prodotto e i nuovi pacchetti si chiamano **Trama**. Il formato `.alab`, i nomi tecnici delle preferenze e il protocollo degli appunti conservano i loro identificatori storici. Il codice Tk è archiviato in `tramastat.py` con i relativi test storici. Le release fino alla 0.70.0 mantengono i nomi originali dei loro archivi ed eseguibili.

