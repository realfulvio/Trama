# Riquadri di ingrandimento nei grafici XY

Un **riquadro di ingrandimento** (plot inset) mostra una porzione ravvicinata dei dati sopra l’area di un grafico XY a pannello singolo, senza duplicare dati, analisi o tabelle e senza modificare i limiti del grafico principale.

È un’impostazione di sola presentazione salvata in `style["plot_insets"]` e gestibile tramite editor dedicato, Inspector, **Formato grafico** e strumento interattivo su tela.

## Dove trovarlo

- **Formato grafico → Riquadri di ingrandimento…** (`Ctrl+Alt+Shift+I`) dal menu o dalla barra comandi.
- **Ispettore grafico → Assi → Riquadri di ingrandimento…** (con anteprima live e conferma al salvataggio della bozza dell’Ispettore).
- **Formato grafico (dialogo completo) → Assi → Riquadri di ingrandimento…**.
- **Modifica riquadri** sulla barra del grafico XY per disegnare un rettangolo di selezione direttamente sul grafico, spostare e ridimensionare i riquadri esistenti (solo quando la modalità modifica è attiva; in modalità normale pan, zoom, annotazioni e tabelle restano invariati).

## Grafici compatibili e limiti

- Supportati i grafici **XY nativi a pannello singolo** (*Serie XY* e *Barre d’errore XY*) con un solo asse numerico primario per direzione (X e Y sinistra), punti, linee, gradini, barre ed error bar, in scala **lineare** o **logaritmica** (limiti strettamente positivi sugli assi logaritmici).
- Fino a **4 riquadri** per grafico, ciascuno con identificatore persistente (`inset-1`, …) e ordine stabile.
- Limiti X/Y finiti e crescenti; posizione e dimensione `[sinistra, alto, larghezza, altezza]` normalizzate all’area del grafico `[0, 1]` con origine in alto a sinistra e dimensione minima `0.05`.
- Combinazioni fuori ambito (**interruzioni assi**, **asse Y destro aggiuntivo**, **pannelli multipli** o grafici non XY) vengono rilevate con motivazione esplicita: in cambio tipo di grafico l’utente viene avvisato prima della conferma e i parametri esistenti restano salvati in stato sospeso e reversibile (tornando a XY o annullando).

## Comportamento, legenda e dati

- Evidenziazione dell’area sorgente e due connettori facoltativi che si adattano alla porzione effettivamente visibile quando si sposta o si ingrandisce il grafico principale; i limiti del riquadro restano indipendenti.
- Copia fedelmente visibilità delle serie, stile, barre d’errore, scale e clipping dall’asse principale risolto.
- La seconda legenda interna al riquadro è disattivata per impostazione predefinita (`legend_visible: false`) e resta separata dalla legenda principale del grafico.
- Modifiche a dati o nomi di serie aggiornano automaticamente i riquadri; spostare o ridimensionare il riquadro non ricalcola alcuna analisi.
- **Applica** crea un solo passo di **Annulla / Ripeti**; **Annulla** ripristina l’anteprima precedente.
- **Esportazione vettoriale**: SVG (con `id="trama-inset:<id>"`), PDF, PNG, anteprima/stampa e layout multipannello (incluso ritaglio pannello). Gli stili predefiniti di figura (*Stili di figura predefiniti*) non includono i riquadri di ingrandimento, che restano legati al singolo grafico.
- Progetto di esempio: [Riquadri-ingrandimento.alab](examples/Riquadri-ingrandimento.alab).

*English guide: [plot-insets.en.md](plot-insets.en.md).*
