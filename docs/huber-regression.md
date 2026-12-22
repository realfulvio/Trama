# Regressione robusta di Huber

**Analizza → Regressione robusta di Huber…** (inglese: *Analyze → Huber robust regression…*; nell'elenco delle analisi è in *Regressione e curve*) stima una risposta numerica da uno o più predittori numerici, riducendo l'influenza delle righe che restano lontane dal modello. A ogni riga usata assegna un **peso** che si può leggere in tabella e nel grafico collegato. Il modello può anche prevedere le righe di un **secondo foglio** del progetto.

È disponibile nell'interfaccia Classica Qt. La ricetta si salva nel progetto (`.alab`) e il risultato segue le modifiche al foglio; le tabelle si esportano in CSV, il grafico in PNG, SVG e PDF. Esempio pronto: `docs/examples/Regressione-Huber.alab`.

## Quando serve

Con i minimi quadrati ogni riga pesa uguale e lo scarto conta al quadrato: basta un valore anomalo della risposta per spostare tutti i coefficienti. Nell'esempio la riga R08 vale 52,7 dove le vicine fanno prevedere circa 17:

| | Minimi quadrati | Huber, k = 1,345 |
| --- | ---: | ---: |
| Intercetta | 3,66 | 2,57 |
| x | 1,63 | 1,95 |
| z | 1,36 | −0,66 |

Il coefficiente di z cambia addirittura segno. Escludendo R08, la stima robusta quasi non si muove (2,54; 1,95; −0,68), mentre quella ai minimi quadrati passa a 2,15; 1,71; 0,42.

## Il modello

Una **risposta** numerica, da **1 a 32 predittori** numerici distinti e l'intercetta, sempre inclusa. La stima è quella M di Huber:

1. si parte dai minimi quadrati ordinari;
2. la **scala** è la mediana di |residuo| / 0,6745;
3. il **peso** è 1 se |residuo| ≤ k · scala, altrimenti k · scala / |residuo|;
4. si risolvono i minimi quadrati pesati e si riparte dal punto 2, finché i residui cambiano meno di 1e-10 in termini relativi.

**k** è la *Costante k di Huber*, un numero finito maggiore di zero (virgola o punto). Il valore proposto, 1,345, conserva circa il 95% dell'efficienza dei minimi quadrati quando gli errori sono davvero normali. Un k più piccolo abbassa il peso di più righe; con un k molto grande tutti i pesi diventano 1 e si torna ai minimi quadrati.

La procedura è quella di `rlm` del pacchetto MASS di R con i valori predefiniti (`psi.huber`, scala MAD, arresto sui residui). Trama aggiunge un controllo: si ferma solo se si è stabilizzata anche la scala. La scala riportata è quella dell'ultima iterazione, come in MASS, e i pesi in tabella sono ricalcolati sui residui finali.

## Leggere i pesi

- **Peso 1**: la riga conta come nei minimi quadrati.
- **Peso minore di 1**: il residuo supera k · scala. Peso 0,1 vuol dire che la riga entra nella stima con un decimo della forza.
- **Un peso basso non elimina la riga.** Partecipa ancora alla stima e resta in tabella. Per toglierla davvero usa *Escludi / includi cella* (**Ctrl+E**) sulla sua risposta, dopo aver controllato il dato: un peso basso segnala uno scarto, non dimostra un errore di misura.
- **Il peso non protegge da ogni punto ad alta leva.** I pesi guardano solo i residui. Una riga con un valore estremo di un *predittore* può attirare la retta verso di sé, lasciare un residuo piccolo e conservare peso 1. Controlla anche i predittori, per esempio con un grafico di dispersione.

## Che cosa non viene riportato

Niente valori p, errori standard o intervalli: quelli dei minimi quadrati ordinari non valgono quando i pesi sono stimati dagli stessi residui. La tabella affianca i coefficienti ai minimi quadrati solo per confronto.

## La finestra

**Invio** esegue, **Esc** annulla, **F1** apre le scorciatoie, **Tab** e **Maiusc+Tab** passano per tutti i campi.

1. **Dati.** *Risposta*, elenco dei *Predittori* (spunta, *Su* e *Giù* per l'ordine), *Etichette di riga*. Sotto l'elenco si legge quante righe sono utilizzabili e quante scartate, divise per motivo. Una colonna di testo compare fra i predittori se la maggior parte delle celle si legge come numero.
2. **Modello.** *Costante k di Huber*.
3. **Previsione.** *Foglio di previsione*, tabella predittore → colonna, *Associa per nome*, *Etichette di riga della previsione*. L'ordine delle colonne nel foglio non conta; due predittori non possono leggere la stessa colonna.
4. **Grafico.** *Grafico dei pesi collegato*.

Un errore riporta alla pagina e al campo giusti.

## Righe usate e scartate

Contano la risposta e i predittori scelti. Una riga è **Esclusa** se una di quelle celle è esclusa, **Incompleta** se ne manca una, ha un **Valore non valido** se una cella contiene testo o un numero non finito, **Usata** altrimenti, in quest'ordine. Il testo non diventa mai zero. Le righe scartate restano nella diagnostica con il motivo, per esempio *Valore mancante in z*. Il filtro delle righe cambia solo la vista: le righe nascoste sono usate, come nelle altre analisi.

## Risultati

| Tabella | Contenuto |
| --- | --- |
| **Riepilogo** | risposta e predittori, righe usate e scartate per motivo, rango, k, scala, iterazioni, stato della stima, ultima variazione dei residui, righe con peso minore di 1, peso minimo, stato delle previsioni |
| **Coefficienti** | intercetta e predittori nelle unità del foglio; accanto, i coefficienti ai minimi quadrati |
| **Diagnostica delle righe** | una riga per ogni riga del foglio: riga di origine, identità, etichetta, esito, osservato, stimato, residuo, peso, motivo |
| **Previsioni esterne** | una riga per ogni osservazione del secondo foglio: previsione oppure motivo per cui manca |
| **Associazione delle colonne** | la colonna letta per ogni predittore |
| **Note** | metodo, lettura dei pesi, limiti |

A schermo, negli appunti e nei file i numeri conservano **tutte le cifre**.

Il **grafico collegato** mostra il peso di ogni riga usata contro il valore stimato. I rombi arancioni sono le righe con peso minore di 1; le otto con il peso più basso hanno il nome. Il grafico legge la diagnostica: titolo, stile ed esportazione non ripetono la stima.

## Quando la stima viene ripetuta

| Modifica | Effetto |
| --- | --- |
| una cella usata o un'esclusione nella risposta o nei predittori | una nuova stima |
| k, risposta o predittori | una nuova stima |
| solo il foglio di previsione, le colonne associate o le etichette | nuove previsioni, **nessuna stima** |
| grafico, stile, lingua | **nessuna stima** |
| Annulla / Ripeti, riapertura nella stessa sessione | risultato già calcolato, **nessuna stima** |

Il progetto salva la ricetta, non le tabelle: dopo aver riavviato Trama la prima apertura calcola una volta. Rinominare il foglio di previsione mantiene il collegamento; se rinomini una sua *colonna*, la finestra la segnala come mancante e chiede di sceglierla di nuovo. Un foglio letto da un'analisi non si può eliminare. Se il foglio manca (progetto incompleto), la stima resta valida e le previsioni sono segnate **Obsolete**.

## Quando Trama rifiuta

- **k** non è un numero finito maggiore di zero.
- **Righe insufficienti**: devono essere più dei coefficienti, intercetta inclusa. Il messaggio dice quante servono, quante ce ne sono e la prima riga scartata.
- **Rango insufficiente**: un predittore è costante o è combinazione lineare degli altri. Il messaggio lo nomina.
- **Scala nulla senza stima esatta**: almeno metà dei residui è nulla e altri no, quindi i pesi non sono definiti. Capita con pochi dati o con una risposta quasi tutta allineata.
- **Mancata convergenza** in 300 iterazioni: nessun risultato parziale.
- **Valori troppo grandi o troppo piccoli** per coefficienti rappresentabili.

Se invece il modello passa per *tutte* le righe, la stima è valida: lo stato è *Stima esatta (scala nulla)* e tutti i pesi sono 1.

Una riga del secondo foglio non prevedibile non ferma mai le altre. Il calcolo si può annullare in ogni momento e non lascia risultati a metà.

## Prestazioni e verifica

50.000 righe × 8 predittori con 50.000 previsioni: circa 0,3 s per stima e previsioni, 0,15 s per le sole previsioni, 25 MiB di memoria di picco (Linux, 4 core, `python tests/bench_huber_regression.py`). La soluzione usa la decomposizione QR a blocchi: nessuna inversa esplicita e nessuna matrice righe × righe.

I casi in `tests/data/huber_regression/` sono calcolati con MASS (`oracolo.R`, `oracolo-extra.R`); Trama li riproduce entro 1e-7. R serve solo per le verifiche, non a Trama.
