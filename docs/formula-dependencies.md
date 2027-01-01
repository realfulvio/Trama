# Ispettore delle dipendenze delle formule

[English](formula-dependencies.en.md) · [Panoramica delle funzionalità](features.md) · [Progetto di esempio](examples/Dipendenze-formule.alab)

Apri **Inserisci → Dipendenze formula…** (`Ctrl+Shift+D`), il menu contestuale sull’intestazione di colonna oppure il pulsante **Dipendenze formula…** nell’editor delle formule per esplorare in modo bidirezionale le relazioni tra colonne sorgente e colonne calcolate.

## Leggere e modificare una formula

In un foglio a più variabili seleziona una cella e apri **Cambia → Proprietà variabili…**. Seleziona una riga per leggere la formula. I colori distinguono le colonne di origine. Con **Modifica formula…** apri l’editor accanto al foglio. Per creare una formula su una colonna di dati scegli **Aggiungi formula…**. Se hai modificato nomi o tipi, confermali con **OK** prima di aprire l’editor. Se c’è già una bozza aperta, torna a quella bozza per applicarla o annullarla.

### Esempio con un angolo in gradi

1. Crea una colonna `Angolo` con i valori 0, 60, 90 e 180. Premi `=` nella prima colonna vuota.
2. Scrivi `=ROUND(`. In **Funzioni** seleziona **Trigonometria** e cerca `cos`. Con `Invio` inserisci `COS()` e posiziona il cursore tra le parentesi.
3. Scrivi `RAD(Angolo)` e premi `→` per uscire da `COS`. Scrivi `, 4)`. La formula completa è `=ROUND(COS(RAD(Angolo)), 4)`. Quando il cursore è sul 4, l’indicazione accanto a **Formula** identifica il secondo argomento di `ROUND`, i decimali. Selezionala per leggere la spiegazione e l’esempio.
4. Premi `Invio` nell’espressione per calcolare 1, 0,5, 0 e −1. **Annulla** nella finestra principale ripristina lo stato precedente.

Quando il campo dell’espressione è vuoto, puoi scrivere il nome completo di una colonna calcolata e premere `Tab` per caricarne la formula. Se hai già scritto una bozza, cambiare il nome mantiene il testo. Se il nuovo nome appartiene a un’altra colonna calcolata, il primo `Invio` nell’espressione seleziona **Sostituisci formula**. Premi di nuovo `Invio` per confermare oppure scegli un nome libero per conservare entrambe le formule.

## Esplorazione e navigazione

- **Colonna corrente e formula.** Il pannello mostra la colonna selezionata con la sua lettera, il tipo (**Formula**, **Sorgente** o **Mancante**) e il testo della formula in forma selezionabile.
- **Usa e Usata da.** In **Usa** compaiono tutte le colonne da cui dipende la colonna corrente (dirette a distanza 1 e indirette a distanza ≥ 2 con un percorso minimo deterministico). In **Usata da** compaiono tutte le colonne calcolate che dipendono dalla colonna corrente, direttamente o indirettamente.
- **Ricerca e legenda.** Il campo di ricerca filtra entrambe le direzioni sui nomi originali delle colonne senza alterare distanze o percorsi. La legenda associa i colori del tema a icone e testo accessibili.
- **Navigazione rapida.** Fai doppio clic su una voce oppure premi **Invio** per selezionare la colonna nel foglio (scorrendola in vista anche su fogli larghi) e aggiornare il pannello. **Torna alla colonna iniziale** ripristina la selezione di partenza. **Esc** chiude il pannello e **F1** apre l’elenco delle scorciatoie da tastiera.

## Copia elenco, diagnosi e anteprima bozza

- **Copia elenco.** Copia negli appunti una tabella TSV a 4 colonne (`Direzione`, `Livello`, `Colonna`, `Percorso`) senza ricalcolare celle o formule; tabulazioni, a capo e separatori nei nomi vengono preservati in forma leggibile senza alterare il numero di campi.
- **Diagnosi di errori strutturali.** Se il foglio contiene riferimenti non risolti o cicli, il pannello mostra il percorso e indica la colonna calcolata in cui intervenire.
- **Anteprima bozza dall’editor.** Quando l’editor delle formule è aperto, il riquadro separato **Bozza non confermata** anticipa le dipendenze, gli eventuali riferimenti mancanti e gli eventuali cicli prima della conferma, senza modificare il progetto, la cronologia Annulla o il file `.alab`.

## Progetto di esempio

Nel [progetto di esempio](examples/Dipendenze-formule.alab) sono definite cinque formule sulle colonne `ID`, `Dose mg`, `Sito` e `Controllo`. Aprendo **Indice** si vedono le dipendenze dirette (`Aggiustata`, `Centrata`) e indirette (`Dose mg`, `Log`); aprendo **Dose mg** si osserva l’impatto nella sezione **Usata da** (`Aggiustata`, poi `Log`, `Indice`, `Centrata`).
