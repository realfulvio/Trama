# Trova nei contenuti del progetto

[English](project-search.en.md)

Per cercare un testo o un valore numerico in più fogli dello stesso progetto, scegli **Modifica → Trova nel progetto…** oppure premi **Ctrl+Alt+F**. Il comando è di sola lettura e lavora sul progetto della scheda attiva; restano disponibili la ricerca dei nomi nel Navigatore (**Ctrl+F**) e **Modifica → Trova nelle celle…** (**Ctrl+H** per sostituire).

1. Scrivi il testo o il numero da cercare nel campo **Trova:** e premi **Invio** oppure **Trova**.
2. Attiva o disattiva in modo indipendente le sezioni **Dati**, **Risultati già disponibili** e **Info**. Intestazioni di colonna, grafici e layout non rientrano nella ricerca.
3. Usa **Maiuscole/minuscole** e **Cella intera** secondo le stesse regole letterali di **Trova nelle celle…**: simboli come `$`, `.` o `*` vengono cercati come caratteri normali e i numeri si trovano sia dalla rappresentazione visualizzata sia dalle cifre memorizzate a precisione piena.

## Risultati, filtri, esclusioni e navigazione

L’elenco mostra **Tipo**, **Foglio**, **Riferimento**, **Stato** e **Anteprima**, ordinati per foglio, riga, colonna e posizione.

- **Aprire una posizione:** premi **Invio** sull’elenco, fai doppio clic oppure scegli **Apri posizione**. Per i risultati si apre anche la scheda della tabella corrispondente; per i fogli Info e le note flottanti (deduplicate per identità della nota) il cursore si sposta sul campo o sul testo trovato.
- **Copia a precisione piena:** **Ctrl+C** o **Copia valore** copiano sempre le cifre memorizzate (`plain_text`), anche quando una colonna mostra un formato arrotondato.
- **Celle escluse e righe filtrate:** esclusioni e filtri di sola vista non rimuovono le corrispondenze e compaiono nella colonna **Stato**. Se apri una riga nascosta dal filtro attivo, il foglio la mostra temporaneamente senza modificare la vista salvata né il filtro.
- **Nessun ricalcolo automatico:** la ricerca legge solo i risultati già calcolati e segnala quanti risultati pendenti non calcolati sono stati saltati.
- **Scansione progressiva e limiti:** la ricerca procede a blocchi con barra di avanzamento e pulsante **Annulla** (se annullata, segnala che l’elenco è incompleto). L’elenco visualizza al massimo **5.000** voci e riporta il conteggio totale a fine scansione.
- **Invalidazione:** se il progetto cambia (modifica, eliminazione o riordino di righe, rinomina, ricalcolo o cambio di scheda progetto), aprire un riferimento obsoleto avvisa e aggiorna la ricerca senza selezionare un’altra cella.

Premi **Esc** per chiudere il pannello e **F1** per aprire l’elenco delle scorciatoie da tastiera. Un progetto di esempio riapribile è disponibile in [Ricerca-progetto.alab](examples/Ricerca-progetto.alab).

![Trova nel progetto in italiano (tema chiaro, 1024×768)](media/project-search/it-light-1024x768.png)
