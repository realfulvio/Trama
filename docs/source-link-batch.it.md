# Collegamenti ai file e aggiornamento sincronizzato

Quando un progetto collega più fogli di lavoro a file CSV, TSV o cartelle `.xlsx` (comprese più schede dello stesso
file Excel), **File → Collegamenti ai file…** (`Ctrl+Alt+U`) consente di controllare, verificare e aggiornare insieme
tutti i fogli selezionati mantenendo inalterati **Aggiorna da file…** (`Ctrl+Shift+U`) e **Collegamento sorgente…**.

## Comandi principali

| Voce di menu / Scorciatoia | Comportamento |
|---|---|
| **File → Collegamenti ai file…** (`Ctrl+Alt+U`) | Attivo da qualsiasi foglio (dati, risultato, grafico, info, layout) se il progetto ha almeno un foglio collegato. Mostra titolo del foglio, percorso usato, tipo, eventuale foglio Excel, chiave e stato dell'ultimo controllo. |
| **Vai al foglio** | Porta subito al foglio di dati selezionato nell'elenco. |
| **Verifica** | Esegue in background (annullabile) una lettura sola per ciascun file fisico distinto e aggiorna la colonna di controllo con conflitti, modifiche pronte, file assenti o schede Excel rinominate senza toccare il progetto. |
| **Aggiorna…** | Rilegge una sola volta ogni file fisico selezionato (condividendo gli stessi byte `.xlsx` fra schede sorelle) e apre l'anteprima unificata **Aggiorna collegamenti ai file**. |

## Anteprima unificata e applicazione atomica

- **Dettaglio e scelte riga per riga**: fai doppio clic su una riga (o premi **Dettaglio…**) per risolvere i conflitti
  con **Mantieni il progetto** / **Usa il file**; le scelte restano conservate finché non confermi **Applica** o annulli.
- **Esclusione esplicita di un foglio**: togli la spunta nella colonna *Foglio* se un'origine presenta un blocco (chiave
  duplicata, formula Excel senza risultato salvato, file mancante o foglio congelato) e applica comunque il sottoinsieme
  valido.
- **Freschezza e Rileggi**: se un file su disco o un foglio in memoria cambia dopo l'anteprima, **Applica** blocca
  l'operazione indicando *Scaduto* e **Rileggi** aggiorna solo i file cambiati senza perdere le scelte sugli altri file.
- **Unico Annulla / Ripeti e ricalcolo ordinato**: dati, identità di riga, formattazioni, esclusioni, formule e metadati
  di collegamento sono applicati atomicamente in un solo passo Annulla/Ripeti. Le ricette dipendenti (incluse unioni
  tra due fogli aggiornati) vengono ricalcolate una volta sola in ordine di dipendenza; i fogli e le analisi non coinvolti
  restano intatti.

## Ripristino di origini spostate o schede rinominate

1. **Cartella del progetto spostata (*Rispetto al progetto*)**: se il percorso assoluto non esiste più ma il file è
   presente nella posizione relativa accanto al file `.alab`, spunta la casella **Usa i file trovati accanto al progetto**
   (o conferma dentro **Dettaglio…**). Trama non applica mai silenziosamente un file diverso senza conferma esplicita.
2. **Origine esterna spostata**: seleziona la riga con *File assente*, premi **Individua…**, scegli il nuovo percorso su
   disco e controlla l'anteprima aggiornata.
3. **Scheda Excel rinominata o sostituita**: apri **Dettaglio…** sulla riga *Scheda assente*, scegli la nuova scheda da
   **Foglio da leggere** e premi **Leggi questo foglio**. Le altre schede dello stesso `.xlsx` restano allineate alla
   medesima revisione del file.
4. **Uso offline**: ogni foglio conserva l'ultima copia confermata dentro il file `.alab`; il progetto si apre, mostra i
   risultati ed è usabile anche quando i file sorgenti non sono raggiungibili.

## Progetto d'esempio e verifiche

- Progetto d'esempio riapribile: `docs/examples/source-link-batch/Collegamenti-sincronizzati.alab` con cartella `Origini/`.
- Test e verifiche consigliate:
  ```sh
  PYTHONPATH=tests python -m unittest tests.test_source_link_batch tests.test_qt_source_link_batch
  xvfb-run -a -s '-screen 0 1600x1000x24' python -m trama_qt.app --smoke OUT --only qt-source-links
  python tests/bench_source_link_batch.py
  ```
