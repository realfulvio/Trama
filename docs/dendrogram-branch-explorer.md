# Esplorare un ramo del dendrogramma

Il comando **Esplora ramo…** permette di ispezionare tutte le foglie appartenenti a qualsiasi nodo di fusione nei dendrogrammi nativi (principali e collegati) di Trama Classica Qt, anche quando il ramo attraversa il taglio corrente o quando non è impostato alcun taglio.

La navigazione esistente dalla singola foglia (clic o doppio clic su una foglia o sulla sua etichetta) resta sempre attiva e invariata.

## Come aprirlo

- **Clic singolo** su un segmento della U di fusione del dendrogramma: seleziona il nodo corrispondente ed evidenzia temporaneamente l’intero sottoalbero sul grafico.
- **Doppio clic** su un segmento della U di fusione: seleziona il nodo e apre subito il pannello **Esplora ramo…**.
- **Pulsante di pagina «Esplora ramo»** sulla barra della pagina del grafico, menu **Visualizza → Esplora ramo…** (`Ctrl+Alt+B`), oppure **menu contestuale (tasto destro)** su un segmento del dendrogramma.
- **Scelta fra nodi vicini**: quando il clic cade vicino a più segmenti (per esempio a una giunzione a T o su rami ravvicinati), Trama propone i candidati ordinati indicando distanza dal puntatore (in pixel), altezza di fusione e numero di foglie.

## Contenuto del pannello e navigazione

Il pannello è una vista temporanea a sola lettura e mostra:

- **Intestazione**: direzione (`Righe` o `Colonne`), numero totale di foglie del ramo, distanza di fusione a piena precisione e indicazione quando il ramo attraversa il taglio attivo.
- **Ricerca**: campo *Cerca didascalia…* (`Ctrl+F` nel pannello) per filtrare l’elenco in tempo reale conservando la selezione corrente quando la voce resta visibile.
- **Elenco delle foglie**: ordinato esattamente nell’ordine visibile del grafico (da sinistra a destra in verticale, dall’alto in basso in orizzontale, anche dopo riordino ottimale delle foglie o inversione degli assi). Le didascalie duplicate restano distinguibili grazie alla posizione visibile (`#`) e all’origine attuale nel foglio.
- **Mostra origine** (o `Invio` / doppio clic su una riga dell’elenco): apre il foglio di origine e seleziona la riga o la colonna per identità, anche dopo un riordino del foglio o l’inserimento di colonne.
- **Copia elenco**: copia negli appunti l’elenco visibile con la distanza di fusione a piena precisione.
- **Chiudi** o `Esc`: chiude il pannello e rimuove l’evidenziazione temporanea dal canvas.

## Stati dell’origine, salvataggio ed export

- **Origine filtrata, eliminata, congelata o assente**: il pannello spiega lo stato corrente tramite banner informativo (`#infoBanner`) e disattiva **Mostra origine** finché la condizione non viene risolta (anche se una riga o colonna viene rimossa mentre il pannello è aperto).
- **Vista non distruttiva**: aprire, filtrare o chiudere il pannello non modifica i dati del foglio, il taglio, le ricette, lo stato di modifica del progetto né ricalcola il clustering.
- **Export e layout**: l’evidenziazione temporanea è disegnata solo a schermo e non compare mai negli export (SVG, PDF, PNG, TIFF), nei layout collegati, nei colori salvati o nel progetto `.alab`. Alla riapertura di un progetto `.alab`, la topologia viene ricostruita direttamente dal grafico corrente.
- **Formattazione dei rami e grafici con soli metadati salvati**: restano invariati l’accesso a *Formato grafico → Formato gerarchico…* (inclusi gli stili per gruppo) e il comportamento dei grafici non nativi con soli metadati salvati.

## Progetto di esempio e schermate

- Progetto riapribile: [Esplora-rami-dendrogramma.alab](examples/Esplora-rami-dendrogramma.alab)
- Pannello Esplora ramo (IT chiaro `1024×768`): [it_light_1024x768.png](media/dendrogram-branch-explorer/it_light_1024x768.png)
- Tema scuro EN (`1024×768`): [en_dark_1024x768.png](media/dendrogram-branch-explorer/en_dark_1024x768.png)
- Disambiguazione candidati vicini: [it_light_nearby_candidates_1024x768.png](media/dendrogram-branch-explorer/it_light_nearby_candidates_1024x768.png)
- Banner origine filtrata e vista stretta (`740×620`): [it_light_filtered_banner_1024x768.png](media/dendrogram-branch-explorer/it_light_filtered_banner_1024x768.png) · [it_light_narrow_740x620.png](media/dendrogram-branch-explorer/it_light_narrow_740x620.png)

*English guide: [dendrogram-branch-explorer.en.md](dendrogram-branch-explorer.en.md).*
