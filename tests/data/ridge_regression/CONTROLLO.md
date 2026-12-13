# Collaudo e consegna

1. **Riproduci il caso.** Usa i CSV compresi nello ZIP e le opzioni esatte sotto. Confronta gli output del motore e quelli ottenuti dalla finestra, tramite CSV esportati o dai modelli effettivamente aperti. Se usi un adattatore per normalizzare i nomi delle colonne, consegnalo insieme all’esito. Riporta eventuali tolleranze e le cause di ogni scarto. Conserva le cifre complete.
2. **Prova il flusso utente.** Apri dal menu, conferma con Invio, verifica Tab e focus, aiuto F1 e annullamento. Salva e riapri un .alab con la funzione attiva e riprova dopo una modifica dei dati. Testa Annulla/Ripeti delle modifiche che scrivono nel progetto. Confronta con la base per risultati preesistenti e per gli eventuali test rossi.
3. **Collauda la finestra.** IT e EN, chiaro/scuro, finestra stretta 1024×768 e larga. Su Windows registra DPI effettivo (96 e 144), risoluzione e sessione. In caso di VM occupata o indisponibile indica «NON PROVATO» per la scala nativa corrispondente. Una prova con `QT_SCALE_FACTOR` va registrata come emulata. Isola le preferenze e i recenti, e lascia la scala della VM come l’hai trovata. Il collaudo con schermata bloccata non verifica la copia negli appunti.
4. **Consegna.** Test di regressione per l’interfaccia in `tests/test_qt_*.py`, test del motore se serve, guida IT/EN, progetto minimo riapribile nella PR, rapporto con benchmark su dati sintetici e schermate. Prova la suite mirata e confronta gli errori con la base quando fai il giro esteso. Misura tempi e picchi senza soglie assolute nei test CI. Lascia dati e progetti personali e credenziali fuori dai materiali da condividere.

## Uso del verificatore

`python verifica.py` controlla che i dati del pacchetto e gli attesi riproducibili concordino. Per controllare Trama esegui `python verifica.py risultato.json` con i dati letti dai risultati reali. Lo schema è quello di **atteso.json**. Ogni struttura è ordinata come il caso descritto. I numeri sono valori JSON e le celle non calcolate sono `null`. Il PASS senza argomento riguarda solo il pacchetto.

## Caso da normalizzare

- `fisso` contiene intercetta, coefficienti in ordine X1, X2 e predizioni sulle otto righe valide. λ = 2,5, senza standardizzazione.
- `cv` contiene fold per riga valida in ordine di foglio, RMSE per λ nell’ordine 0,5 / 2,5 / 10, λ scelto e le predizioni fuori campione del λ scelto nello stesso ordine di foglio. Usa 4 fold, seme 17, senza standardizzazione. `scartate` riporta la riga 9.
