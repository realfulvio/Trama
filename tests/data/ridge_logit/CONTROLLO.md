# Collaudo Claude

## Casi riproducibili

1. **Fisso.** Importa `dati/binario.csv`. Risposta Esito, evento `si`, predittori Dose e Segnale, standardizzazione attiva, λ = 2. Intercetta attesa circa −2,2813496398.
2. **Separato e collineare.** Importa `dati/separato.csv`. Stessa risposta e predittori, standardizzazione spenta, λ = 1. Segnale è due volte Dose, con separazione completa. Il fit ha stime finite. Il coefficiente di Segnale è due volte quello di Dose entro la tolleranza.
3. **CV ed esterno.** Torna a `binario.csv`, standardizza, griglia 0,125 / 1 / 8 / 64, 3 fold, seme 241. Attesi λ scelto 1 e log-loss media circa 0,3986284138. Importa `esterno.csv` in un secondo foglio e associa Dose a Misura, Segnale a Intensità. La quarta riga è incompleta e la quinta non valida. Sono attese tre previsioni valide.
4. Per ogni caso estrai un JSON dai modelli delle tabelle **mostrate dalla finestra**, a piena precisione, con chiavi in `atteso.json`. Il JSON è solo uno strumento di collaudo, l’export utente può restare CSV. Per il caso CV usa `cv_path` nella sequenza dei λ della griglia, `folds` e `oof` nell’ordine del foglio, e `external` nell’ordine di `esterno.csv`. Gli stati canonici dell’estrazione sono `OK`, `Incomplete` e `Invalid`. Le probabilità mancanti valgono `null`.
5. Esegui `python verifica.py fisso fisso.json`, `python verifica.py separato separato.json` e `python verifica.py cv cv.json`. Tolleranza assoluta 1e-8 sui numeri e confronto esatto di fold, ordine, stati e identificativi. Rigenera l’atteso con `python oracolo.py`.

## Ricette, interazione e carico

- Ripeti cambiando l’esito positivo e, nel caso fisso, controlla il cambio di segno dei coefficienti e le probabilità complementari. Prova λ nullo, classi non valide, predittore costante, numero di fold oltre la classe più piccola e associazione esterna incompleta. Il campo pertinente deve ricevere il focus e il messaggio.
- Salva/Riapri, Modifica parametri, modifica una cella di stima e Annulla/Ripeti. Verifica una riga esclusa e il ricalcolo dei fold. In un caso in cui una colonna varia solo nel fold di verifica, controlla il trattamento della costante in addestramento. Verifica con un contatore che modificare esclusivamente Intensità del foglio esterno cambi la probabilità senza alcun fit.
- Su un progetto della base con logistica ordinaria, Firth e ridge lineare, controlla che apertura e modifica parametri conservino metodi e risultati. Prova la nuova ricetta con salvataggio, copia delle cifre, export CSV e grafico log-loss–λ in PNG, SVG e PDF.
- Misura 50.000 righe × 8 predittori, 5 fold e almeno 8 valori di λ. Registra tempi a freddo, previsioni esterne, picco di memoria e annullamento. Mantieni reattivo il dialogo quando il lavoro richiede tempo. È lecito riusare i parametri del candidato vicino quando la convergenza a ogni λ è verificata.
- Smoke Classica Qt in IT/EN, tema chiaro e scuro, finestra 1024×768 e finestra grande. Su Windows al 100% e 150% nativi verifica Tab, F1, Invio, focus degli errori, riapertura e log-loss–λ. Distingui misure reali ed emulate.
