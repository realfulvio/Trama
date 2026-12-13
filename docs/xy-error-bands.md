# Fasce continue per gli intervalli Y nei grafici XY

[English version](xy-error-bands.en.md) · [Progetto di esempio](examples/Fasce-intervalli-XY.alab)

Nei grafici XY nativi con intervalli verticali (**Barre di errore XY**), ogni serie può mostrare la propria incertezza come **Barre** (predefinito) oppure come **Fascia** continua tra limite inferiore e limite superiore.

## Dove si imposta

- **Formato grafico → Serie → Intervalli**: scegli **Barre** o **Fascia** per singola serie, imposta il **Colore fascia** tramite il campo esadecimale o il campione colore (vuoto usa il colore attivo della serie) e regola l’**Opacità** (da `0,01` a `1`, predefinita `0,22`).
- **Ispettore → Dati → Intervalli**: espone gli stessi controlli con anteprima immediata sul grafico, **Applica**, **Annulla** e **Ripristina sezione**.

## Regole di disegno e dominio

- **Geometria e ordine**: la fascia collega il profilo inferiore e quello superiore dietro la linea della serie, con una sola voce in legenda e un solo artista `PolyCollection` per serie.
- **Tratti contigui**: ogni tratto richiede almeno 2 punti contigui con limiti validi. Un valore mancante, una riga esclusa o un limite assente interrompono il tratto; un punto isolato non disegna fascia.
- **Ordine crescente di X**: la fascia segue l’ordine crescente di X nel foglio. Se i punti validi contengono duplicati o inversioni di X, la conferma viene bloccata sulle serie coinvolte; se l’anomalia nasce da una modifica successiva dei dati, la fascia viene sospesa con avviso fino al ripristino dell’ordine.
- **Assi logaritmici**: i punti con limiti fuori dominio (`<= 0` su asse logaritmico) separano la fascia senza mai tagliare o schiacciare un limite a zero.
- **Errori orizzontali e limiti dati**: le barre orizzontali X continuano a essere disegnate e i limiti dei dati (compresi gli errori X) rimangono invariati.
- **Configurazioni fuori perimetro**: barre, gradini, secondo asse Y, assi interrotti, riquadri di ingrandimento, assi non numerici/di probabilità e anteprime importate non disegnano la fascia; Trama segnala l’incompatibilità e conserva lo stile della serie recuperabile.

## Persistenza, esportazione e collegamento al foglio

- Tipo, colore e opacità della fascia vengono salvati nel file `.alab` solo quando differiscono dai predefiniti, mantenendo piena compatibilità con i progetti 0.152 e preservando le chiavi serie dopo rinomina e riordino.
- Le modifiche supportano **Annulla** e **Ripeti** (`Ctrl+Z` / `Ctrl+Y`).
- Le esportazioni **SVG**, **PDF**, **PNG** e i **layout collegati** mostrano la stessa geometria; in SVG e PDF la fascia resta vettoriale.
- **Esplora punti** e il foglio sorgente affiancato continuano a selezionare le osservazioni della serie e a riportare alla riga del foglio.

![Finestra Formato grafico in italiano (tema chiaro, 1024×768)](media/xy-error-bands/it-light-1024x768-dialog.png)
